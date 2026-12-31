# Android Native → Windows Native · UI/UX 전수 비교

See the [settings follow-up plan](SETTINGS_PARITY.md) for Android and web reference screens, submenu changes and acceptance checks.
## Follow-up verification on main 429b0d1

The first nine batches were merged. The later compact chip and inline tag updates are included. Recheck the following independently of successful builds.

- B01/C10 — Settings now uses a panel within the main window, a 640 DIP breakpoint and a maximum card width of 600 DIPs. The drawer control should fit its label, stay under 160 DIPs wide and keep a 44 DIP touch target.
- D15 — Compare Android WorkProgress and TurnUsage with identical data. A 1,000 input, 900 cached, 55 output turn displays 100 ordinary input and 1,055 total. Expand the same line without a popup. Inspect context separately in /status.
- E02 — Verify the narrow right margin and left follow-up line, author tag, time in Korea, copy action, bold selectable request and rounded thread composer.
- WindowsViewTests writes synthetic images only when MARUI_UI_SNAPSHOTS is set. The PR job uploads them separately from the installer. Compare them with Android native rendering before sign-off.

## Current implementation and verification

The initial implementation covers phases 1–9. The historical checklist records the original findings. Its boxes remain open until paired runs confirm the complete experience. See the [implementation log](#implementation-log) for changes and the [merged baseline](https://github.com/syj5385/MARUI-AI/pull/76) for the first nine phases.

| Batch | Evidence | Scope still to verify |
| --- | --- | --- |
| 1–3 | [68 Windows tests and installer](https://github.com/syj5385/MARUI-AI/actions/runs/52755595740) | Editing, draft conflict, reconnect, live quota and approval responses |
| 4–6 | [72 Windows tests and installer](https://github.com/syj5385/MARUI-AI/actions/runs/52756992999) | Two accounts, revision conflicts, external effects, scale and keyboard navigation |
| 7–9 | 72 local .NET tests, Windows-targeted cross-build and expanded WPF fixtures | Physical multi-monitor setup, protected input, schedule execution, live runner and actual installation |

### Remaining differences

- The library catalog still exposes technical metadata. Some tool, share, diagnostics, optimization and SDK details need dedicated Android-style rows, sorting and richer status updates.
- Secret entry uses masked fields. Test multiline credentials and review the settings and secure-card policy choices separately. The quick card defaults to per-use confirmation. Full batch linking and schedule reassignment need more work.
- Direct tool schedules accept JSON. File-bound and advanced review settings, player/live media, background job updates and interrupted delivery require integration tests.
- Paired screenshot comparisons, accessibility checks, mobile gestures mapped to desktop input, high DPI and Korean IME tests are pending. The client uses WPF-native text metrics and desktop window chrome.

## Phase 0 baseline

Phase 0 · 2026-12-30 · local `windows` at `3961338` · source review only

Android Native defines the shared experience. This snapshot compares Java and Android resources with WPF and the Gateway in the same checkout. No paired device run, visual sign-off or deployed-server check has taken place in this audit.

**First repair batch** — A03–A04, D11–D13 and E03/E07. Start with a new key, send a prompt, reconnect during a reply and reopen both chat styles. Ensure the answer is visible, a draft survives and a chip edit persists. Keep approval and secure-input work isolated from live credentials.

| Scope | 동일 구현 | 부분 구현 | 미구현 | 오류 | Windows 제외 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Settings group labels and common order only | 6 groups / 16 entries | — | — | — | 2 entries covered in X |
| Workflow checks | 0 signed off | 73 | 31 | 21 | 7 |

The two rows measure different things. The 125 shared checks below are work items, not a completion percentage. One screen can have multiple checks. The page index is a navigation aid and adds no checks.

- **동일 구현** requires a match within the stated scope. The workflow totals exclude matching labels and resource data.
- **부분 구현** has a corresponding Windows path with differences or unresolved behavior. **미구현** means no equivalent was located in the reviewed flow.
- **오류** identifies incompatible code paths or payloads. The user-visible effect still needs reproduction. **Windows 제외** records platform scope assumptions for review.
- Each open box describes the Android target, Windows finding or check, then source links in Android → Windows → Gateway order. For missing features the Windows link points to the nearest entry point. Check a box after paired verification and record the build, evidence and remaining exceptions.

## Phase 1 · first repair batch

The counts and source lines above and below describe the phase 0 baseline. Retain them for comparison. The following items await paired visual verification.

| IDs | Windows change | Remaining check |
| --- | --- | --- |
| A03–A04 | Read defaults and replies, submit the profile or later with optional session ID, suppress shared setup | Fresh account, split panes, save and reconnect |
| D11–D12 | Retain existing history and streaming flow and rerun WPF fixtures | Interrupt a live stream and reconnect |
| D13 | Restore failed drafts and attachments in the active pane, retain a newer draft and warn on ambiguous delivery | Mixed uploads, queue, follow-ups and switching during pending requests |
| E03 | Ask before replacing a different prompt | Decline and accept with Korean IME input |
| E06–E07 | Use separate keyword fields, validate Unicode lengths and save by PUT | Verify persisted edits across clients |

Local checks passed for 66 .NET tests and 19 Gateway tests. Existing model instructions, key guidance, Gateway routes and Android flows stay unchanged. No live secrets or device actions are needed for these fixtures.

## Settings map · 동일 구현 for shared names and relative order

[Settings:32](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Settings.java#L32) · [SettingsWindow:165](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L165) · [Android login labels](../MaruiAndroidNative/app/src/main/res/values/strings.xml#L23)

| Group | Android order | Windows order |
| --- | --- | --- |
| S01 · 세션 및 에이전트 | 일반 설정 → 대화 세션 → 예약 및 자동 메시지 → 알림 설정 → 스마트폰 데이터 | 일반 설정 → 대화 세션 → 예약 및 자동 메시지 → 알림 설정 |
| S02 · 화면 및 테마 | 일반 옵션 → 글꼴 → 테마 → 앱 아이콘 → 채팅창 | 일반 옵션 → 글꼴 → 테마 → 채팅창 |
| S03 · Tool 및 Secret | 스킬 라이브러리 → Secret 및 Key → Gateway SDK | 스킬 라이브러리 → Secret 및 Key → Gateway SDK |
| S04 · 실행 환경 | Task Runner → Tool Runner | Task Runner → Tool Runner |
| S05 · 친구 및 실험실 | 친구 관리 → 실험실 | 친구 관리 → 실험실 |
| S06 · 지원 및 피드백 | 개선 요구사항 | 개선 요구사항 |

Compare the footer separately for 로그아웃, version and credits. Keep APK updates in X06. The drawer's 대화 세션 opens conversations. The identically named settings entry opens memory and permissions.

## Resource comparison

- **동일 구현 · theme data** — Android and Windows `themes.json` are byte-identical. Check actual resource application in B.
- **부분 구현 · error text** — [Android ui.json](../MaruiAndroidNative/app/src/main/assets/ui.json#L313) includes `invalid_network_address` with “주소 형식을 확인하세요. 계정, 비밀번호, 쿼리는 입력할 수 없습니다.” The [Windows copy](src/MaruiWindowsNative.Core/Assets/ui.json#L312) omits this entry. This is the only line difference.
- **동일 구현 · vector data** — 33 matching names have identical ordered path strings across [Android drawables](../MaruiAndroidNative/app/src/main/res/drawable) and [Windows icons](src/MaruiWindowsNative.App/Controls/Icons.xaml). Compare stroke, scaling, tint and actual placement separately.
- **부분 구현 · icon coverage** — 14 of 47 Android `ic_*` resources lack a same-name Windows `Icon_*` key. Check `add_item`, `card_graph`, `clock`, `eraser`, `filter`, `help`, `person_add`, `resume`, `schedule_pause`, `schedule_run`, `selected`, `stop`, `tag_dot` and `work_list` for renamed or programmatically drawn equivalents. Windows adds `min`, `max` and `restore`.

### Shared control text

Compare [Android strings](../MaruiAndroidNative/app/src/main/res/values/strings.xml#L8), [Windows header](src/MaruiWindowsNative.App/Views/MainWindow.xaml#L46) and [Windows composer](src/MaruiWindowsNative.App/Controls/ChatPaneControl.xaml#L138). Some labels are accessibility names or tooltips. Preserve shortcut hints separately.

| Control | Android | Windows |
| --- | --- | --- |
| Header, left to right | 대화 목록, brand, 예약 실행 내역, 캘린더 | 대화 목록, brand, 예약 실행 내역, 캘린더, 화면 고정 (항상 위), 최소화, 최대화, 닫기 |
| Split | 이 대화창 닫기 / 좌우 대화창 바꾸기 | 분할 창 닫기 / 좌우 대화창 바꾸기 |
| Attach | 첨부 추가 | 첨부 (드래그 앤 드롭 또는 Ctrl+V 지원) |
| Planning | ✦ Plan | Plan |
| Send | 보내기 | 전송 (Enter · 줄바꿈 Shift+Enter) |
| Model | 모델 | 모델 선택 ▾ |
| /usage suggestion | 모델 사용량 | 모델 사용량 및 한도 확인 |

## Repair order

1. Reproduce the first batch above with fixtures. Then cover all contract findings in order of risk, starting with consent and destructive writes. The error IDs are A03, A04, E07, F02, F05, F10, G01, G06, G07, H01, H09, I02, I03, I04, I05, I08, I10, J02, J13, K03, K11.
2. Match the common shell and controls in A–B, then the drawer, conversation, chips, cards and media in C–F.
3. Complete settings, automation, calendar, tools and social flows in G–K. Keep desktop extensions separate from the common menu order.
4. Run the paired screen checks below and review X before declaring parity.

## A · Sign-in and navigation

- [ ] **A01 · 부분 구현** 서버 주소 · Gateway 키 — Align 다시 시도 → 다시 연결, 키 발급 → Gateway 키 발급 and 사용 안내 → 서버 안내. Compare disabled submit, offline retry and help links. ([MainActivity:240](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/MainActivity.java#L240) · [MainWindow:166](src/MaruiWindowsNative.App/Views/MainWindow.xaml#L166))
- [ ] **A02 · 부분 구현** 자동 로그인 — Compare cold start, expired keys, changing servers and clearing credentials after logout. ([GatewayKeyStore:1](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/GatewayKeyStore.java#L1) · [DpapiKeyStore:1](src/MaruiWindowsNative.App/Platform/DpapiKeyStore.cs#L1))
- [ ] **A03 · 오류** 안녕하세요, 아래 내용을 알려주세요. — Windows checks required/needs_setup. Test a fresh key against the defaults/reply response. ([FirstSetup:22](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/FirstSetup.java#L22) · [MainWindow.xaml:315](src/MaruiWindowsNative.App/Views/MainWindow.xaml.cs#L315) · [first_setup:32](../app/first_setup.py#L32))
- [ ] **A04 · 오류** 다음에 하기 · 제출 — Map skip and assistant_name/user_name/tone to the actual name/address/personality or later request. Reconnect after each choice. ([FirstSetup:68](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/FirstSetup.java#L68) · [ChatPaneControl.xaml:342](src/MaruiWindowsNative.App/Controls/ChatPaneControl.xaml.cs#L342) · [first_setup:12](../app/first_setup.py#L12))
- [ ] **A05 · 부분 구현** 로그아웃 — Compare confirmation, cancel and return to login. Verify no previous owner's session or draft remains visible. ([MainActivity:456](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/MainActivity.java#L456) · [MainWindow.xaml:215](src/MaruiWindowsNative.App/Views/MainWindow.xaml.cs#L215))
- [ ] **A06 · 부분 구현** 뒤로 가기 — Check nested page → conversation → new conversation → exit against Esc, close and hide-to-tray. ([MainActivity:598](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/MainActivity.java#L598) · [MainWindow.xaml:405](src/MaruiWindowsNative.App/Views/MainWindow.xaml.cs#L405))
- [ ] **A07 · 부분 구현** 화면 분할 — Android uses orientation and available width. Check both session identities through resize, collapse and restore across Windows split and dock thresholds. ([MainActivity:532](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/MainActivity.java#L532) · [PaneLayout:1](src/MaruiWindowsNative.Core/Services/PaneLayout.cs#L1))
- [ ] **A08 · 부분 구현** 개선 요구사항 바로가기 — Compare the brand gesture with desktop right-click and the settings route. ([ChatBrand:1](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/ChatBrand.java#L1) · [MainWindow.xaml:1](src/MaruiWindowsNative.App/Views/MainWindow.xaml.cs#L1))

## B · Shared controls and appearance

- [ ] **B01 · 부분 구현** 설정 · 하위 화면 — Check Android full width through 640 dp, sheet, compact and expanded presentations against desktop windows. Match title, back, close and footer positions. ([Page:118](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Page.java#L118) · [SettingsWindow:119](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L119))
- [ ] **B02 · 부분 구현** 확인 · 취소 — Replace remaining system message boxes where shared. Verify focus return, outside click, destructive action order and multiline errors. ([DialogPanel:1](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/DialogPanel.java#L1) · [SettingsWindow:119](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L119))
- [ ] **B03 · 부분 구현** 선택 메뉴 — Inspect rounded corners, theme fill, arrow, selected row, hover, scrolling and Escape for every selector. Check custom menus separately. ([Dropdown:1](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Dropdown.java#L1) · [Dropdowns:1](src/MaruiWindowsNative.App/Controls/Dropdowns.xaml#L1))
- [ ] **B04 · 부분 구현** 스크롤 — Compare thumb width, track, visibility at rest, wheel and touchpad movement, long content and nested scrolling. ([Page:1](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Page.java#L1) · [Scrolling:1](src/MaruiWindowsNative.App/Controls/Scrolling.xaml#L1))
- [ ] **B05 · 부분 구현** 아이콘 — Compare glyph, size, stroke, baseline and pressed tint. Check for black rectangles after pointer clicks and visible keyboard focus. ([Appearance:1](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Appearance.java#L1) · [Icons:1](src/MaruiWindowsNative.App/Controls/Icons.xaml#L1))
- [ ] **B06 · 부분 구현** 일반 옵션 → 화면 글자 크기 — Android 14–22, Windows 12–22. Compare live sample, numeric badge, release to apply and persistence. ([Settings:117](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Settings.java#L117) · [SettingsWindow:564](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L564))
- [ ] **B07 · 미구현** 메시지당 첨부 총용량 — Add the selector and limit feedback. Check the next upload at and above the limit. ([Settings:178](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Settings.java#L178) · [SettingsWindow:564](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L564))
- [ ] **B08 · 부분 구현** 글꼴 → 글꼴 라이선스 — Compare selection, immediate application, fallback and license navigation. Windows clips long license text. ([DisplaySettings:26](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/DisplaySettings.java#L26) · [SettingsWindow:593](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L593))
- [ ] **B09 · 부분 구현** 테마 — Compare palette order, active marker and reset. Align the Windows caption 테마 (화이트 11종) with Android. ([DisplaySettings:291](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/DisplaySettings.java#L291) · [SettingsWindow:649](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L649))
- [ ] **B10 · 부분 구현** 포인트 색 직접 선택 · 의도칩 배경색 — Compare RGB and HEX editing, preview, contrast, invalid input, cancel and restore against desktop HEX controls. ([DisplaySettings:422](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/DisplaySettings.java#L422) · [SettingsWindow:649](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L649))
- [ ] **B11 · 부분 구현** 채팅창 — Compare card width, text size and live preview. Use ＋ 새 대화 시작 for the 메신저형 and 타임라인형 choices. Verify that cancellation preserves the current draft. ([DisplaySettings:89](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/DisplaySettings.java#L89) · [SettingsWindow:757](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L757))
- [ ] **B12 · 부분 구현** 긴 텍스트 편집 — Compare left-aligned Markdown, header edit icon, full editor, cancel, save conflict and return to the same tree node. ([Page:790](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Page.java#L790) · [MarkdownEditorWindow:1](src/MaruiWindowsNative.App/Views/MarkdownEditor.cs#L1))

## C · Conversation drawer

- [ ] **C01 · 부분 구현** 대화 세션 — Compare Android narrow full screen and 35% width clamped to 320–384 with Windows overlay and dock. Verify dim layer, close and selected row. ([SessionDrawer:37](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/SessionDrawer.java#L37) · [SessionDrawerControl:180](src/MaruiWindowsNative.App/Views/SessionDrawerControl.cs#L180))
- [ ] **C02 · 부분 구현** 일반 → ＋ 새 대화 시작 → 고정된 세션 → 태그 → 친구 공유 대화 → 일반 세션 — Check order with empty groups, pinned active session, tags, shared sessions and pagination. Keep the footer reachable. ([Sessions:114](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Sessions.java#L114) · [SessionDrawerControl:180](src/MaruiWindowsNative.App/Views/SessionDrawerControl.cs#L180))
- [ ] **C03 · 부분 구현** 고정된 세션 — Compare pin/unpin, pinned_at order, active session deduplication, refresh and restart. ([Sessions:204](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Sessions.java#L204) · [SessionDrawerControl:180](src/MaruiWindowsNative.App/Views/SessionDrawerControl.cs#L180))
- [ ] **C04 · 부분 구현** 태그 — Check 등록된 태그가 없습니다., color dots, multiple filters, clear and per-key local persistence. ([Sessions:255](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Sessions.java#L255) · [SessionDrawerControl:180](src/MaruiWindowsNative.App/Views/SessionDrawerControl.cs#L180))
- [ ] **C05 · 부분 구현** 친구 공유 대화 · 친구 관리 — Check incoming count, shared_session_id navigation, selected state and return from management. ([Sessions:330](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Sessions.java#L330) · [SessionDrawerControl:180](src/MaruiWindowsNative.App/Views/SessionDrawerControl.cs#L180))
- [ ] **C06 · 부분 구현** 일반 세션 → 더 보기 — Compare 50 dp rows, 44 dp targets, ellipsis, relative time, unread and 답변 완료 / 응답 중 / 열림. Append without jumping. ([Sessions:362](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Sessions.java#L362) · [SessionDrawerControl:223](src/MaruiWindowsNative.App/Views/SessionDrawerControl.cs#L223))
- [ ] **C07 · 부분 구현** 세션 작업 — Compare how the row reveals 화면 분할 → 상단에 고정 / 고정 해제 → 태그 → 이름 변경 → 삭제 or 대화 초기화 for shared chats. ([Sessions:431](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Sessions.java#L431) · [SessionDrawerControl:180](src/MaruiWindowsNative.App/Views/SessionDrawerControl.cs#L180))
- [ ] **C08 · 부분 구현** 확인 · 대화 이름 변경 — Check cancel, blank and duplicate names, deletion of current session and list refresh after failure. ([Sessions:512](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Sessions.java#L512) · [SessionDrawerControl:180](src/MaruiWindowsNative.App/Views/SessionDrawerControl.cs#L180))
- [ ] **C09 · 부분 구현** 태그 설정 → 편집 / ＋ 새 태그 만들기 — Compare color, name, delete and assignment. Test closing after 저장 before Windows 적용 against Android immediate edits. ([Sessions:534](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Sessions.java#L534) · [SessionDrawerControl:416](src/MaruiWindowsNative.App/Views/SessionDrawerControl.cs#L416))
- [ ] **C10 · 부분 구현** 설정 · 업데이트 내역 · 키 관리 — Align 서버 업데이트 내역 with 업데이트 내역. Verify permission gating, loading, empty history and external link. ([Sessions:57](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Sessions.java#L57) · [FriendsAndFeedbackWindows:287](src/MaruiWindowsNative.App/Views/FriendsAndFeedbackWindows.cs#L287))
- [ ] **C11 · 부분 구현** 수신 상태 — Compare foreground refresh and event-driven updates with a second client. Verify unread state clears only for the viewed session. ([Chat:1262](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Chat.java#L1262) · [MainWindow.xaml:333](src/MaruiWindowsNative.App/Views/MainWindow.xaml.cs#L333))

## D · Chat and delivery

- [ ] **D01 · 부분 구현** 새 대화 — Compare greeting and default requests 이번 주 할 일 정리, 오늘 일정 · 예약 확인, Ubuntu Runner 상태 with Windows 무엇을 도와드릴까요? and a single default. ([Chat:1018](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Chat.java#L1018) · [ChatPaneControl.xaml:285](src/MaruiWindowsNative.App/Controls/ChatPaneControl.xaml.cs#L285))
- [ ] **D02 · 부분 구현** 자주 쓰는 요청 추가 · 자주 쓰는 요청 편집 — Match three slots, optional label and request, long press/right-click, deletion and immediate send. ([Chat:1210](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Chat.java#L1210) · [ChatPaneControl.xaml:402](src/MaruiWindowsNative.App/Controls/ChatPaneControl.xaml.cs#L402))
- [ ] **D03 · 부분 구현** 상단 상태 · Silent · Plan — Compare connection, model, shared human-only mode, Plan indicator, placeholder and composer visibility. ([Chat:371](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Chat.java#L371) · [ChatPaneControl.xaml:80](src/MaruiWindowsNative.App/Controls/ChatPaneControl.xaml.cs#L80))
- [ ] **D04 · 부분 구현** 스크롤 중 상단바와 입력창 — Check upward reading, pinned headers, jump to bottom and new deltas without forced scrolling. ([Chat:260](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Chat.java#L260) · [ChatPaneControl.xaml:126](src/MaruiWindowsNative.App/Controls/ChatPaneControl.xaml.cs#L126))
- [ ] **D05 · 부분 구현** 모델 및 추론 수준 — Compare backend, model, default effort and available choices with fixed low/medium/high/xhigh. Verify new, existing and shared sessions. ([Settings:274](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Settings.java#L274) · [ChatPaneControl.xaml:1680](src/MaruiWindowsNative.App/Controls/ChatPaneControl.xaml.cs#L1680))
- [ ] **D06 · 부분 구현** /status → 세션 정보 — Compare autocomplete, keyboard selection, permission and session details with desktop message box. ([ChatCommands:16](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/ChatCommands.java#L16) · [ChatPaneControl.xaml:1452](src/MaruiWindowsNative.App/Controls/ChatPaneControl.xaml.cs#L1452))
- [ ] **D07 · 미구현** 세션 정보에서 분기 — Expose fork and confirm the new session opens with the intended history. ([Sessions:670](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Sessions.java#L670) · [ChatPaneControl.xaml:1452](src/MaruiWindowsNative.App/Controls/ChatPaneControl.xaml.cs#L1452))
- [ ] **D08 · 부분 구현** /usage → 모델 한도 — Replace raw response display with usage, remaining bars, reset time, refresh and inaccessible-key state. ([ModelUsage:21](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/ModelUsage.java#L21) · [ChatPaneControl.xaml:1469](src/MaruiWindowsNative.App/Controls/ChatPaneControl.xaml.cs#L1469))
- [ ] **D09 · 부분 구현** 사진·동영상 · 모든 파일 — Align 사진·동영상 첨부 and 파일 첨부. Verify picker cancel, mixed selection, duplicate names and removal. ([AttachmentMenu:1](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/AttachmentMenu.java#L1) · [ChatPaneControl.xaml:63](src/MaruiWindowsNative.App/Controls/ChatPaneControl.xaml.cs#L63))
- [ ] **D10 · 부분 구현** 첨부 미리보기 — Compare folding three or more items with wrap. Check thumbnails, size, retry and removal without losing the prompt. ([Media:1](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Media.java#L1) · [ChatPaneControl.xaml:1599](src/MaruiWindowsNative.App/Controls/ChatPaneControl.xaml.cs#L1599))
- [ ] **D11 · 부분 구현** 이전 대화 — Check first 100, offset pagination, scroll anchor, empty history and pending turn recovery after reopening. ([Chat:613](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Chat.java#L613) · [ConversationData:1](src/MaruiWindowsNative.Core/Services/ConversationData.cs#L1))
- [ ] **D12 · 부분 구현** 답변 스트리밍 — Verify message.delta, final message.content and turn.completed in both views. Test reconnect, duplicate events, stop and switching panes mid-turn. ([RunWatcher:127](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/RunWatcher.java#L127) · [ChatPaneControl.xaml:1368](src/MaruiWindowsNative.App/Controls/ChatPaneControl.xaml.cs#L1368))
- [ ] **D13 · 부분 구현** 전송 실패 — Windows clears input before completion. Check draft and attachments survive rejection. Distinguish uncertain execution from safe retry. ([Chat:677](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Chat.java#L677) · [ChatPaneControl.xaml:1251](src/MaruiWindowsNative.App/Controls/ChatPaneControl.xaml.cs#L1251))
- [ ] **D14 · 미구현** 즉시 보내기 · 대기 취소 — Provide per-request controls for queued messages. Verify ordering and cancellation before dispatch. ([Chat:842](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Chat.java#L842) · [ChatPaneControl.xaml:1286](src/MaruiWindowsNative.App/Controls/ChatPaneControl.xaml.cs#L1286))
- [ ] **D15 · 부분 구현** 작업 진행 · 작업 기록 — Compare elapsed time, token counts, current step, recent report, history expansion and copy after reload. ([WorkProgress:57](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/WorkProgress.java#L57) · [ChatPaneControl.xaml:936](src/MaruiWindowsNative.App/Controls/ChatPaneControl.xaml.cs#L936))
- [ ] **D16 · 미구현** 계획 검토 — Add approval, revision and cancellation on the existing plan. Verify state through reload. ([Transcript:677](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Transcript.java#L677) · [ChatPaneControl.xaml:936](src/MaruiWindowsNative.App/Controls/ChatPaneControl.xaml.cs#L936) · [main:3534](../app/main.py#L3534))
- [ ] **D17 · 미구현** 실행 결과 — Add running job input, cancellation and selectable result detail. Verify completion after navigating away. ([Transcript:754](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Transcript.java#L754) · [ChatPaneControl.xaml:936](src/MaruiWindowsNative.App/Controls/ChatPaneControl.xaml.cs#L936))

## E · Intent chips and replies

- [ ] **E01 · 부분 구현** 의도칩 — Check the single-line summary, timestamp and arrow at narrow widths. Only the summary toggles replies. The arrow toggles the request. Verify the left line and ＋/− marker while scrolling the pinned header. ([IntentTimeline:378](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/IntentTimeline.java#L378) · [ChatPaneControl.xaml:432](src/MaruiWindowsNative.App/Controls/ChatPaneControl.xaml.cs#L432))
- [ ] **E02 · 부분 구현** 후속 요청 — Compare pen icon with desktop text action, inline draft, cancel and per-thread targeting. ([ThreadComposer:105](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/ThreadComposer.java#L105) · [ChatPaneControl.xaml:655](src/MaruiWindowsNative.App/Controls/ChatPaneControl.xaml.cs#L655))
- [ ] **E03 · 부분 구현** 원문 복사 · 다시 보내기 — Check the three plain icons below the request. Copy uses the full text. Resend asks before replacing a different draft. ([IntentTimeline:432](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/IntentTimeline.java#L432) · [ChatPaneControl.xaml:538](src/MaruiWindowsNative.App/Controls/ChatPaneControl.xaml.cs#L538))
- [ ] **E04 · 부분 구현** 실패한 요청 — Compare swipe with desktop actions. Check 재시도 warning, delete and five-second undo. ([IntentTimeline:94](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/IntentTimeline.java#L94) · [ChatPaneControl.xaml:725](src/MaruiWindowsNative.App/Controls/ChatPaneControl.xaml.cs#L725))
- [ ] **E05 · 미구현** 실패한 후속 요청 수정 — Restore editable request before retry and prevent duplicate execution. ([IntentTimeline:151](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/IntentTimeline.java#L151) · [ChatPaneControl.xaml:725](src/MaruiWindowsNative.App/Controls/ChatPaneControl.xaml.cs#L725))
- [ ] **E06 · 부분 구현** 요청 칩 편집 — Check the live single-line preview and optional tag row while editing the title and two separate keywords. Verify restore and cancel. ([IntentTimeline:179](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/IntentTimeline.java#L179) · [ChatPaneControl.xaml:796](src/MaruiWindowsNative.App/Controls/ChatPaneControl.xaml.cs#L796))
- [ ] **E07 · 오류** 요청 칩 저장 — Use PUT, currently PATCH. Enforce title 1–40 and up to two distinct keywords of 1–16 characters. Verify persistence. ([IntentTimeline:182](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/IntentTimeline.java#L182) · [ChatPaneControl.xaml:851](src/MaruiWindowsNative.App/Controls/ChatPaneControl.xaml.cs#L851) · [main:3487](../app/main.py#L3487) · [main:444](../app/main.py#L444))
- [ ] **E08 · 부분 구현** 답변 본문 — Compare headings, lists, links, code copy, wide tables, selection, wrapping and dark theme in both views. ([MarkdownTable:1](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/MarkdownTable.java#L1) · [MarkdownView:1](src/MaruiWindowsNative.App/Controls/MarkdownView.cs#L1))

## F · Approval, previews and media

- [ ] **F01 · 부분 구현** 추가 확인 — Compare question order, required answers, custom input, submit lock and restoring answered forms. ([Cards:56](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Cards.java#L56) · [InteractiveCards:270](src/MaruiWindowsNative.App/Controls/InteractiveCards.cs#L270))
- [ ] **F02 · 오류** 실행 승인 — Windows posts to singular approval. Route by approval ID to approvals/{approval_id} or vault-reviews/{approval_id}. Check expired and repeated decisions. ([Approvals:81](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Approvals.java#L81) · [InteractiveCards:66](src/MaruiWindowsNative.App/Controls/InteractiveCards.cs#L66) · [main:4181](../app/main.py#L4181) · [main:4164](../app/main.py#L4164))
- [ ] **F03 · 부분 구현** 기술 정보 · 권한 · 시간 연장 — Compare expansion, account, one-time, continuing and conditional grants, rejection, 종료 and 10분 연장. Check final status. ([Approvals:118](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Approvals.java#L118) · [InteractiveCards:83](src/MaruiWindowsNative.App/Controls/InteractiveCards.cs#L83))
- [ ] **F04 · 미구현** 패키지 · 스킬 충돌 · 재승인 — Add decision-specific details and choices. Never turn scoped consent into general approval. ([Approvals:277](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Approvals.java#L277) · [InteractiveCards:88](src/MaruiWindowsNative.App/Controls/InteractiveCards.cs#L88))
- [ ] **F05 · 오류** 보안 입력 — Windows uses turn secure-input. Follow artifact preview secure/challenge and secure/deliver. Verify cancellation and resume with synthetic values. ([Cards:198](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Cards.java#L198) · [InteractiveCards:246](src/MaruiWindowsNative.App/Controls/InteractiveCards.cs#L246) · [main:3741](../app/main.py#L3741) · [main:3750](../app/main.py#L3750))
- [ ] **F06 · 부분 구현** 계정 선택 · 임시 사용 · 저장 — Compare new and existing accounts, capture protection, masked fields and cleanup on close. ([Cards:270](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Cards.java#L270) · [CaptureGuard:1](src/MaruiWindowsNative.App/Platform/CaptureGuard.cs#L1))
- [ ] **F07 · 부분 구현** 실행 및 실시간 보기 — Compare consent, connection, polling, disconnect, close and return to the same session. ([Cards:88](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Cards.java#L88) · [MediaViewerWindow:244](src/MaruiWindowsNative.App/Controls/MediaViewerWindow.cs#L244))
- [ ] **F08 · 부분 구현** 시각화 카드 — Compare embedded and expanded sizing against actual card width. Retain form state on theme changes and return. ([Previews:190](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Previews.java#L190) · [HtmlCardControl:180](src/MaruiWindowsNative.App/Controls/HtmlCardControl.cs#L180))
- [ ] **F09 · 부분 구현** 시각화 카드 실행 확인 — Verify one card updates through submission, result, failure, retry and reopen. Never replay writes during restore. ([HtmlPreview:467](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/HtmlPreview.java#L467) · [HtmlCardControl:285](src/MaruiWindowsNative.App/Controls/HtmlCardControl.cs#L285))
- [ ] **F10 · 오류** interactive — Windows dispatch handles html/ui but lacks explicit interactive handling. Test a standalone interactive artifact and fallback. ([Previews:1](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Previews.java#L1) · [ChatPaneControl.xaml:1065](src/MaruiWindowsNative.App/Controls/ChatPaneControl.xaml.cs#L1065) · [artifacts:129](../app/artifacts.py#L129))
- [ ] **F11 · 부분 구현** 첨부 파일 — Compare one collapsed list below the card, file purpose, download errors and non-HTML attachments. Keep inputs when toggling. ([Transcript:825](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Transcript.java#L825) · [HtmlCardControl:329](src/MaruiWindowsNative.App/Controls/HtmlCardControl.cs#L329))
- [ ] **F12 · 부분 구현** 사진 — Compare thumbnail, expanded view, zoom, save, share and close against desktop save and clipboard. ([Media:586](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Media.java#L586) · [MediaViewerWindow:17](src/MaruiWindowsNative.App/Controls/MediaViewerWindow.cs#L17))
- [ ] **F13 · 부분 구현** 동영상 · 오디오 — Check inline play, seek, pause, replay, interruption, unsupported codec and stopping on close. ([Media:616](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Media.java#L616) · [MediaViewerWindow:138](src/MaruiWindowsNative.App/Controls/MediaViewerWindow.cs#L138))
- [ ] **F14 · 부분 구현** 카드 강조 — Compare glow radius, duration, colors and cleanup when a running card completes. ([CardGlow:1](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/CardGlow.java#L1) · [CardGlowBorder:1](src/MaruiWindowsNative.App/Controls/CardGlowBorder.cs#L1))

## G · General settings, memory and storage

- [ ] **G01 · 오류** 일반 설정 → 모델 — Compare saved default_backend/default_model/default_reasoning_effort and auxiliary_backend/auxiliary_model/auxiliary_reasoning_effort with Windows default_reasoning, aux_model and aux_reasoning. Reload both clients. ([Settings:402](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Settings.java#L402) · [SettingsWindow:285](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L285) · [main:275](../app/main.py#L275) · [main:2139](../app/main.py#L2139))
- [ ] **G02 · 미구현** 프록시 및 패키지 저장소 — Add operator-only proxy and Python, Docker and npm registry controls. Check visibility for ordinary keys. ([Settings:429](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Settings.java#L429) · [SettingsWindow:255](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L255))
- [ ] **G03 · 부분 구현** 저장공간 관리 — Compare usage totals and cache clearing with category navigation and post-cleanup refresh. ([ResultCenter:379](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/ResultCenter.java#L379) · [SettingsWindow:320](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L320))
- [ ] **G04 · 미구현** 대화 및 첨부 파일 · 생성 결과 및 작업공간 · 예약 실행 결과 — Add drill-down, size sorting, item selection, confirmation and result counts. ([ResultCenter:392](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/ResultCenter.java#L392) · [SettingsWindow:320](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L320))
- [ ] **G05 · 미구현** Task Runner · 워크스페이스 · 캐시 및 임시 데이터 · 휴지통 — Check per-channel paths, trash, restore, empty workspace and full reset with distinct confirmations. ([ResultCenter:442](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/ResultCenter.java#L442) · [SettingsWindow:320](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L320))
- [ ] **G06 · 오류** 대화 세션 → 새 기억 저장 언어 — Windows writes memory_language to general. Use the separate general/memory-language endpoint and read back. ([Settings:509](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Settings.java#L509) · [SettingsWindow:370](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L370) · [main:2093](../app/main.py#L2093))
- [ ] **G07 · 오류** 기억문서 — Windows expects documents/items at the root. Follow topics and load documents by path. Verify empty and nested topics. ([Settings:579](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Settings.java#L579) · [SettingsWindow:393](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L393) · [main:2244](../app/main.py#L2244))
- [ ] **G08 · 부분 구현** 기억문서 → 파일 — Compare file tree, read-only and editable states, revision conflicts, save, discard and navigation. ([Settings:723](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Settings.java#L723) · [SettingsWindow:431](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L431))
- [ ] **G09 · 부분 구현** 도구 승인과 외부 기억 권한 — Compare document title, access check, editor, save feedback and reopen. ([Settings:504](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Settings.java#L504) · [SettingsWindow:386](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L386))

## H · Automation and notification preferences

- [ ] **H01 · 오류** 예약 및 자동 메시지 → 예약 관리 — Windows reads schedules from overview. Read data and verify one active and one paused item. Distinguish empty from load failure. ([Automation:300](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Automation.java#L300) · [SettingsWindow:464](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L464) · [schedules:1119](../app/schedules.py#L1119))
- [ ] **H02 · 미구현** 실행 설정 — Add 예약 메시지 사용, 대화에서 예약 관리 허용, 놓친 예약 처리, 실행 전 오류 재시도 횟수 and 실행 기록 보관 기간 (일). ([Automation:52](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Automation.java#L52) · [SettingsWindow:451](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L451))
- [ ] **H03 · 부분 구현** 예약 작업 — Windows exposes some card actions. Check pause, resume, run now and delete from both list and card, plus confirmation and refresh. ([Automation:398](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Automation.java#L398) · [InteractiveCards:340](src/MaruiWindowsNative.App/Controls/InteractiveCards.cs#L340))
- [ ] **H04 · 미구현** 말로 예약하기 · 예약 추가 · 예약 수정 — Add session, name, notification, repetition, time and end conditions. Check edit round trip. ([Automation:431](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Automation.java#L431) · [SettingsWindow:451](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L451))
- [ ] **H05 · 미구현** 단순 메시지 · AI 작업 · 도구 직접 실행 — Compare model choice, 도구 선택, parameter validation, JSON and preview before saving. ([Automation:504](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Automation.java#L504) · [SettingsWindow:451](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L451))
- [ ] **H06 · 미구현** Gateway 실행 기록 — Add category filters, paging, details, retry, redelivery and deletion. Distinguish retry from resending a result. ([Automation:649](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Automation.java#L649) · [SettingsWindow:451](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L451))
- [ ] **H07 · 부분 구현** 알림 설정 — Compare device opt-in, reception status, test flow, sound, preview and failure choices. Preserve desktop notification delivery. ([Automation:161](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Automation.java#L161) · [SettingsWindow:482](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L482))
- [ ] **H08 · 미구현** 알림 종류 · 알림 조건 — Expose shared, direct, approval and skip_open preferences alongside requested, schedule and tool. Check across clients. ([Automation:161](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Automation.java#L161) · [SettingsWindow:547](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L547))
- [ ] **H09 · 오류** 방해 금지 — Windows sends dnd_enabled and silently catches errors. Use quiet and time/exception settings. Restore the previous value and report failed saves. ([Automation:161](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Automation.java#L161) · [SettingsWindow:540](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L540) · [schedules:30](../app/schedules.py#L30) · [schedules:1168](../app/schedules.py#L1168))

## I · Results and calendar

- [ ] **I01 · 부분 구현** 예약 실행 내역 — Check navigation from settings and unread badge, return position, empty state and pagination. ([ResultCenter:57](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/ResultCenter.java#L57) · [ResultCenterWindow:1](src/MaruiWindowsNative.App/Views/ResultCenterWindow.cs#L1))
- [ ] **I02 · 오류** 결과 필터 — Windows uses filter. Send category with all/unread/failed and page via before. Check rows under data. ([ResultCenter:102](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/ResultCenter.java#L102) · [ResultCenterWindow:92](src/MaruiWindowsNative.App/Views/ResultCenterWindow.cs#L92) · [result_inbox:110](../app/result_inbox.py#L110))
- [ ] **I03 · 오류** 예약 실행 결과 — Read message.content in turn details alongside files. Check read acknowledgement and unread count after closing. ([ResultCenter:346](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/ResultCenter.java#L346) · [ResultCenterWindow:169](src/MaruiWindowsNative.App/Views/ResultCenterWindow.cs#L169) · [result_inbox:128](../app/result_inbox.py#L128))
- [ ] **I04 · 오류** 결과 삭제 — Replace delete_all and unconfirmed single delete with delete, confirm and either ids or through. Test concurrent arrivals on disposable data. ([ResultCenter:161](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/ResultCenter.java#L161) · [ResultCenterWindow:59](src/MaruiWindowsNative.App/Views/ResultCenterWindow.cs#L59) · [result_inbox:100](../app/result_inbox.py#L100) · [result_inbox:139](../app/result_inbox.py#L139))
- [ ] **I05 · 오류** 월간 달력 — Windows sends month with start/end. Use action list and month YYYY-MM. Check month boundaries and selected day. ([CalendarPanel:251](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/CalendarPanel.java#L251) · [CalendarPanelControl:132](src/MaruiWindowsNative.App/Views/CalendarPanelControl.cs#L132) · [calendar_contract:53](../app/calendar_contract.py#L53))
- [ ] **I06 · 부분 구현** 날짜별 일정 — Compare today, selection, overflow, time order, detail and source conversation link. ([CalendarPanel:348](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/CalendarPanel.java#L348) · [CalendarPanelControl:275](src/MaruiWindowsNative.App/Views/CalendarPanelControl.cs#L275))
- [ ] **I07 · 미구현** 추가 · 표시 항목 — Add personal and tool selection, persisted filters and corresponding empty states. ([CalendarPanel:135](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/CalendarPanel.java#L135) · [CalendarPanelControl:132](src/MaruiWindowsNative.App/Views/CalendarPanelControl.cs#L132))
- [ ] **I08 · 오류** 개인 일정 추가 — Nest fields in event. Test all-day exclusive end, overlap confirmation, repeat, reminder, location and notes. ([CalendarPanel:1001](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/CalendarPanel.java#L1001) · [CalendarPanelControl:343](src/MaruiWindowsNative.App/Views/CalendarPanelControl.cs#L343) · [calendar_contract:53](../app/calendar_contract.py#L53))
- [ ] **I09 · 미구현** 개인 일정 수정 · 수정 범위 선택 — Add edit and one/future/all scopes. Preserve occurrence and revision. ([CalendarPanel:756](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/CalendarPanel.java#L756) · [CalendarPanelControl:275](src/MaruiWindowsNative.App/Views/CalendarPanelControl.cs#L275))
- [ ] **I10 · 오류** 삭제 범위 선택 — Replace bare id with change containing event_id, revision, occurrence and scope. Test stale edit rejection. ([CalendarPanel:791](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/CalendarPanel.java#L791) · [CalendarPanelControl:293](src/MaruiWindowsNative.App/Views/CalendarPanelControl.cs#L293) · [calendar_contract:53](../app/calendar_contract.py#L53))

## J · Skill library, secrets and SDK

- [ ] **J01 · 부분 구현** 스킬 라이브러리 → 내 스킬 — Compare seven ordered tabs with Windows list and folder entry. Check builtin and user skill visibility. ([SkillLibrary:21](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/SkillLibrary.java#L21) · [SettingsWindow:800](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L800))
- [ ] **J02 · 오류** 스킬 추가 → 스킬 검토 — Windows posts import_folder. Send folder source, name and files for review, then PUT the confirmed install. Check cancellation before writing. ([Tools:178](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Tools.java#L178) · [SettingsWindow:812](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L812) · [main:365](../app/main.py#L365) · [main:1561](../app/main.py#L1561) · [main:1914](../app/main.py#L1914))
- [ ] **J03 · 미구현** 새 스킬 작성 · 파일 추가 — Add ZIP, tree, text and binary handling, validation, preview, edit, export and delete. ([Tools:244](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Tools.java#L244) · [SettingsWindow:800](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L800))
- [ ] **J04 · 미구현** 실행 도구 — Add search, type/scope/state filters, sort, grouping and multi-select actions. ([SkillLibrary:291](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/SkillLibrary.java#L291) · [SettingsWindow:800](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L800))
- [ ] **J05 · 미구현** 도구 상세 — Compare permissions, execution arguments, JSON result, versions and rollback. ([Tools:376](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Tools.java#L376) · [SettingsWindow:800](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L800))
- [ ] **J06 · 미구현** 세션 스킬 — Add session list, detail and session-specific availability checks. ([SkillLibrary:65](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/SkillLibrary.java#L65) · [SettingsWindow:800](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L800))
- [ ] **J07 · 미구현** 공용 도구 — Add shared tool list and detail with ownership and permissions. ([SkillLibrary:106](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/SkillLibrary.java#L106) · [SettingsWindow:800](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L800))
- [ ] **J08 · 미구현** 설치 관리 → 도구 설치 기록 · 승인된 패키지 — Add catalog, detail and refresh after approval changes. ([SkillLibrary:52](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/SkillLibrary.java#L52) · [SettingsWindow:800](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L800))
- [ ] **J09 · 미구현** 검증 및 최적화 → 스킬 최적화 — Add diagnostics, cleanup policies, review and explicit execution. ([SkillLibrary:563](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/SkillLibrary.java#L563) · [SettingsWindow:800](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L800))
- [ ] **J10 · 미구현** 기본 설정 → 자동 수정 횟수 · 도구 최초 실행 승인 — Match disabled and 1–5 retries, permission choices and revision checks. ([Tools:32](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Tools.java#L32) · [SettingsWindow:800](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L800))
- [ ] **J11 · 부분 구현** Secret 및 Key → 비밀값 목록 — Compare categories, masked rows and empty state. Use dummy credentials only. ([VaultSettings:100](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/VaultSettings.java#L100) · [SettingsWindow:843](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L843))
- [ ] **J12 · 미구현** 비밀값 신규 등록 · 상세 정보 및 수정 — Add category-specific inputs, validation and protected editing. ([VaultSettings:249](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/VaultSettings.java#L249) · [SettingsWindow:843](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L843))
- [ ] **J13 · 오류** 비밀값 삭제 — Windows issues DELETE on a child path. Follow vault POST operations and review linked schedules before confirming. ([VaultSettings:198](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/VaultSettings.java#L198) · [SettingsWindow:869](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L869) · [main:1714](../app/main.py#L1714) · [main:1723](../app/main.py#L1723))
- [ ] **J14 · 미구현** 도구 연결 관리 — Add 신규 연결, 연결 정보 수정, 승인 방식 변경, 예약 변경 확인 and 연결 해제. Check account and field mapping. ([VaultLinks:73](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/VaultLinks.java#L73) · [SettingsWindow:843](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L843))
- [ ] **J15 · 미구현** 사용 현황 — Show usage and affected tools without exposing values. ([VaultSettings:148](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/VaultSettings.java#L148) · [SettingsWindow:843](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L843))
- [ ] **J16 · 부분 구현** Gateway SDK — Compare search, groups, method detail, parameters and examples with desktop results. ([Tools:632](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Tools.java#L632) · [SettingsWindow:887](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L887))

## K · Execution, friends and support

- [ ] **K01 · 부분 구현** Task Runner → 상태 보기 — Replace raw channels/storage JSON with status and refresh. Verify unavailable runner and denied access. ([Tools:786](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Tools.java#L786) · [SettingsWindow:925](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L925))
- [ ] **K02 · 미구현** 접속 채널 → 폴더별 용량 — Add connect/disconnect, workspace navigation, text preview and file download. ([Tools:794](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Tools.java#L794) · [SettingsWindow:925](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L925))
- [ ] **K03 · 오류** Tool Runner — Both poll at 10 seconds. Windows reads used_slots/active and total_slots/capacity. Bind occupied, slots, waiting and oldest_seconds. Test saturation and stop polling on close. ([RunnerMonitor:66](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/RunnerMonitor.java#L66) · [SettingsWindow:959](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L959) · [tool_files:173](../app/tool_files.py#L173))
- [ ] **K04 · 미구현** 친구 관리 → 내 표시 이름 변경 — Add editing and verify restricted accounts. ([FriendsPanel:95](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/FriendsPanel.java#L95) · [FriendsAndFeedbackWindows:21](src/MaruiWindowsNative.App/Views/FriendsAndFeedbackWindows.cs#L21))
- [ ] **K05 · 부분 구현** 친구 검색 및 요청 — Compare no matches, duplicate requests, search result actions, existing friends and delete confirmation. ([FriendsPanel:32](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/FriendsPanel.java#L32) · [FriendsAndFeedbackWindows:49](src/MaruiWindowsNative.App/Views/FriendsAndFeedbackWindows.cs#L49))
- [ ] **K06 · 부분 구현** 친구 요청 → 받은 요청 — Compare accept, reject, count and refresh after a second device responds. ([FriendsPanel:220](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/FriendsPanel.java#L220) · [FriendsAndFeedbackWindows:140](src/MaruiWindowsNative.App/Views/FriendsAndFeedbackWindows.cs#L140))
- [ ] **K07 · 미구현** 보낸 요청 — Add pending list and cancellation. ([FriendsPanel:220](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/FriendsPanel.java#L220) · [FriendsAndFeedbackWindows:140](src/MaruiWindowsNative.App/Views/FriendsAndFeedbackWindows.cs#L140))
- [ ] **K08 · 부분 구현** 친구 공유 대화 — Check master and guest entry, reset, removal and open session refresh. ([FriendsPanel:505](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/FriendsPanel.java#L505) · [FriendsAndFeedbackWindows:140](src/MaruiWindowsNative.App/Views/FriendsAndFeedbackWindows.cs#L140))
- [ ] **K09 · 부분 구현** 실험실 — Compare shared_ai_include_context copy, default, save error and persistence. ([FriendsPanel:525](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/FriendsPanel.java#L525) · [SettingsWindow:976](src/MaruiWindowsNative.App/Views/SettingsPanel.cs#L976))
- [ ] **K10 · 부분 구현** 개선 요구사항 — Compare latest first, 더 보기, status, detail and return after writing. ([Improvements:25](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Improvements.java#L25) · [FriendsAndFeedbackWindows:185](src/MaruiWindowsNative.App/Views/FriendsAndFeedbackWindows.cs#L185))
- [ ] **K11 · 오류** 개선 요구 작성 — Windows sends content alone. Supply the required request_id and reuse it on retry to prevent duplicates. ([Improvements:73](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Improvements.java#L73) · [FriendsAndFeedbackWindows:247](src/MaruiWindowsNative.App/Views/FriendsAndFeedbackWindows.cs#L247) · [main:98](../app/main.py#L98) · [main:2934](../app/main.py#L2934))

## X · Android-specific scope

- **X01 · Windows 제외** 스마트폰 데이터 — App notification and SMS collection, import, per-key access, protection, retention, storage and deletion rely on the phone. ([MobileSettings:32](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/MobileSettings.java#L32))
- **X02 · Windows 제외** /mobile · 기기 전용 실행 내역 — Keep local records, device-only results, deletion and background workers on Android. ([MobileChat:124](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/MobileChat.java#L124))
- **X03 · Windows 제외** 스마트폰 예약 확인 · 예약 수정 — Exclude phone-local schedules only. Gateway schedules remain in H. ([MobileSchedules:170](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/MobileSchedules.java#L170))
- **X04 · Windows 제외** 요청 위젯 — Android launcher placement and widget setup. ([WidgetSettings:1](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/WidgetSettings.java#L1))
- **X05 · Windows 제외** 앱 아이콘 — Android launcher alias selection. Desktop branding remains in scope. ([AppIcons:1](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/AppIcons.java#L1))
- **X06 · Windows 제외** 앱 업데이트 필요 · 새 버전 안내 — APK install and mandatory update flow only. Keep version and server history visible. ([AppUpdater:195](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/AppUpdater.java#L195))
- **X07 · Windows 제외** 이 기기에서 앱 알림 설정 — Android permission, FCM registration and system channels. Shared preferences remain in H. ([Automation:108](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Automation.java#L108))

## Windows-only regression checks

- [ ] W01 · [GatewayTrust:1](src/MaruiWindowsNative.Core/Services/GatewayTrust.cs#L1) Check Windows system trust with no file and host-specific CA selection. Verify mismatched hosts fail and one server's selection does not affect another.
- [ ] W02 · [MainWindow:1](src/MaruiWindowsNative.App/Views/MainWindow.xaml#L1) Check rounded corners, pin, drag, resize, maximize, restore, minimize and close to tray across monitors.
- [ ] W03 · [TrayPopupWindow:1](src/MaruiWindowsNative.App/Controls/TrayPopupWindow.xaml#L1) Check themed tray menu, launch at sign-in, reopen, single-instance activation and explicit quit.
- [ ] W04 · [TrayNotificationPresenter:40](src/MaruiWindowsNative.App/Platform/TrayNotificationPresenter.cs#L40) · [TrayNotificationWindow.xaml:13](src/MaruiWindowsNative.App/Controls/TrayNotificationWindow.xaml.cs#L13) Check rounded theme cards, bottom-right work area, up to three visible, queue, seven-second timeout, no focus theft, click target, dismissal, sound and 테스트 알림 보내기. Verify no duplicate system toast.
- [ ] W05 · [ChatPaneControl.xaml:1](src/MaruiWindowsNative.App/Controls/ChatPaneControl.xaml.cs#L1) Check paste, file drop, right-click, keyboard navigation and Korean IME composition before Enter.

## Paired screen verification · pending

| Pass | Setup | Evidence to keep |
| --- | --- | --- |
| Geometry | Same data and font setting, Android phone and tablet, Windows narrow, split and maximized at 100%, 125%, 150% and 200% | Paired captures at comparable logical widths. Record margins, row height, icon and text baselines, truncation, scrollbars and popup placement. |
| Input | Touch, long press, swipe and Back versus mouse, right-click, wheel, Tab, Shift+Tab, Enter and Esc | Record action order, accessible names, focus return, hover, selection and draft retention. |
| Appearance | Light, dark and custom accent, smallest and largest text, both chat styles | Check contrast, disabled and pressed states, long Korean labels, code, tables, two-level chips and live theme changes. |
| State | Empty, populated, loading, offline, denied, validation error, timeout, retry, success, restart | Record exact captions, error and completion copy, pending state, list position and persisted result. |
| Ownership | Disposable fresh, returning, restricted, operator and shared accounts | Compare visibility and permissions. Switch keys and verify no cross-account rows or cached secrets. |
| Gateway | Same revision and seeded fixtures, interrupted stream and stale revisions | Record method, route, redacted field names, response and read-back. Never replay uncertain writes automatically. |

Use [Windows view tests](tests/MaruiWindowsNative.Tests/WindowsViewTests.cs) and [Android unit tests](../MaruiAndroidNative/app/src/test/java/kr/marui/chat) for regression coverage. A passing mock test alone cannot establish live API compatibility or visual parity.

| ID | Android / Windows / Gateway builds | Scenario | Expected and observed | Evidence | Decision |
| --- | --- | --- | --- | --- | --- |
| — | — | Pending paired run | — | — | — |

## Android page index

The 116 explicit `new Page(` sites below include repeated entry points and dynamic titles. A dash means the call supplies no explicit size constant. Inline cards, custom dialogs, menus, overlays and generated rows are tracked by workflow above. The index does not count unique screens.

| Android source | Title or title fragment | Explicit size |
| --- | --- | --- |
| [AppUpdater:195](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/AppUpdater.java#L195) | 앱 업데이트 필요 / 새 버전 안내 | COMPACT |
| [Automation:28](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Automation.java#L28) | 예약 및 자동 메시지 | — |
| [Automation:52](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Automation.java#L52) | 실행 설정 | — |
| [Automation:108](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Automation.java#L108) | 이 기기에서 앱 알림 설정 | — |
| [Automation:161](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Automation.java#L161) | 알림 설정 | — |
| [Automation:300](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Automation.java#L300) | 예약 관리 | — |
| [Automation:412](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Automation.java#L412) | 확인 | COMPACT |
| [Automation:431](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Automation.java#L431) | 예약 추가 / 예약 수정 | — |
| [Automation:504](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Automation.java#L504) | 도구 선택 | — |
| [Automation:534](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Automation.java#L534) | name (dynamic) | — |
| [Automation:649](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Automation.java#L649) | Gateway 실행 기록 | — |
| [CalendarPanel:135](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/CalendarPanel.java#L135) | 추가 | COMPACT |
| [CalendarPanel:154](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/CalendarPanel.java#L154) | 표시 항목 | COMPACT |
| [CalendarPanel:756](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/CalendarPanel.java#L756) | 수정 범위 선택 | COMPACT |
| [CalendarPanel:791](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/CalendarPanel.java#L791) | 삭제 범위 선택 | COMPACT |
| [CalendarPanel:1001](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/CalendarPanel.java#L1001) | 개인 일정 추가 / 개인 일정 수정 | — |
| [Cards:57](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Cards.java#L57) | 추가 확인 | COMPACT |
| [Cards:88](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Cards.java#L88) | 실행 및 실시간 보기 | — |
| [Chat:1213](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Chat.java#L1213) | 자주 쓰는 요청 추가 / 자주 쓰는 요청 편집 | COMPACT |
| [DisplaySettings:56](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/DisplaySettings.java#L56) | 글꼴 라이선스 | — |
| [DisplaySettings:65](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/DisplaySettings.java#L65) | Dynamic title | — |
| [DisplaySettings:423](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/DisplaySettings.java#L423) | 의도칩 배경색 / 포인트 색 직접 선택 | COMPACT |
| [FriendsPanel:32](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/FriendsPanel.java#L32) | 친구 관리 | — |
| [FriendsPanel:525](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/FriendsPanel.java#L525) | 실험실 | — |
| [HtmlPreview:467](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/HtmlPreview.java#L467) | 시각화 카드 실행 확인 | COMPACT |
| [Improvements:25](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Improvements.java#L25) | 개선 요구사항 | — |
| [Improvements:73](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Improvements.java#L73) | 개선 요구 작성 | — |
| [IntentTimeline:182](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/IntentTimeline.java#L182) | 요청 칩 편집 | SHEET |
| [Media:586](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Media.java#L586) | 사진 or file name | EXPANDED |
| [MobileChat:95](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/MobileChat.java#L95) | 수집 기록 삭제 | SHEET |
| [MobileChat:124](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/MobileChat.java#L124) | 스마트폰 데이터 · 기기 전용 | — |
| [MobileChat:167](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/MobileChat.java#L167) | 수집 기록 삭제 | SHEET |
| [MobileChat:186](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/MobileChat.java#L186) | 기기 전용 실행 내역 | — |
| [MobileChat:193](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/MobileChat.java#L193) | 서버 기록 자동 삭제 | SHEET |
| [MobileChat:214](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/MobileChat.java#L214) | 기기 전용 결과 | — |
| [MobileChat:224](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/MobileChat.java#L224) | 수집 기록 | — |
| [MobileSchedules:170](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/MobileSchedules.java#L170) | 예약 수정 | — |
| [MobileSchedules:228](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/MobileSchedules.java#L228) | Dynamic title (dynamic) | — |
| [MobileSchedules:299](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/MobileSchedules.java#L299) | 스마트폰 예약 확인 | SHEET |
| [MobileSettings:32](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/MobileSettings.java#L32) | 스마트폰 데이터 | — |
| [MobileSettings:120](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/MobileSettings.java#L120) | 수집 중단 | SHEET |
| [MobileSettings:169](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/MobileSettings.java#L169) | 앱 알림 수집 | — |
| [MobileSettings:261](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/MobileSettings.java#L261) | Dynamic title | — |
| [MobileSettings:319](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/MobileSettings.java#L319) | 문자 수집 | — |
| [MobileSettings:339](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/MobileSettings.java#L339) | 과거 문자 가져오기 | — |
| [MobileSettings:368](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/MobileSettings.java#L368) | 문자 기록 / sms / from / to | — |
| [MobileSettings:375](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/MobileSettings.java#L375) | Gateway 키별 접근 권한 | — |
| [MobileSettings:407](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/MobileSettings.java#L407) | 민감정보 보호 | — |
| [MobileSettings:424](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/MobileSettings.java#L424) | sms / 문자 보관 기간 / 알림 보관 기간 | SHEET |
| [MobileSettings:450](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/MobileSettings.java#L450) | 저장 공간 관리 | — |
| [MobileSettings:487](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/MobileSettings.java#L487) |  기록을 모두 삭제할까요? (dynamic) | SHEET |
| [MobileSettings:507](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/MobileSettings.java#L507) | 수집 데이터 관리 | — |
| [MobileSettings:577](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/MobileSettings.java#L577) | source (dynamic) | — |
| [MobileUi:161](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/MobileUi.java#L161) | 삭제 확인 | SHEET |
| [MobileUi:203](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/MobileUi.java#L203) | Dynamic title (dynamic) | SHEET |
| [ModelUsage:21](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/ModelUsage.java#L21) | 모델 한도 | — |
| [Page:726](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Page.java#L726) | 도구 최초 실행 확인 | COMPACT |
| [Page:771](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Page.java#L771) | 확인 | COMPACT |
| [Page:790](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Page.java#L790) | Dynamic title | EXPANDED |
| [Previews:190](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Previews.java#L190) | 시각화 카드 | PREVIEW |
| [ResultCenter:57](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/ResultCenter.java#L57) | 예약 실행 내역 | — |
| [ResultCenter:334](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/ResultCenter.java#L334) | 예약 실행 결과 · 스마트폰 | — |
| [ResultCenter:346](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/ResultCenter.java#L346) | 예약 실행 결과 | — |
| [ResultCenter:379](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/ResultCenter.java#L379) | 저장공간 관리 | — |
| [ResultCenter:392](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/ResultCenter.java#L392) | 대화 및 첨부 파일 | — |
| [ResultCenter:402](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/ResultCenter.java#L402) | 생성 결과 및 작업공간 | — |
| [ResultCenter:415](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/ResultCenter.java#L415) | name (dynamic) | — |
| [ResultCenter:442](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/ResultCenter.java#L442) | 상태 보기 | — |
| [ResultCenter:443](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/ResultCenter.java#L443) | 휴지통 / /workspace/ (dynamic) | — |
| [ResultCenter:493](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/ResultCenter.java#L493) | 러너 완전 초기화 / 워크스페이스 비우기 | — |
| [SecurePreview:19](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/SecurePreview.java#L19) | 보안 입력 | — |
| [Sessions:33](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Sessions.java#L33) | 대화 세션 | — |
| [Sessions:41](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Sessions.java#L41) | 대화 세션 | — |
| [Sessions:57](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Sessions.java#L57) | 업데이트 내역 | — |
| [Sessions:514](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Sessions.java#L514) | 확인 | COMPACT |
| [Sessions:535](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Sessions.java#L535) | 태그 설정 | COMPACT |
| [Sessions:568](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Sessions.java#L568) | 태그 편집 | COMPACT |
| [Sessions:623](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Sessions.java#L623) | 대화 이름 변경 | COMPACT |
| [Sessions:671](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Sessions.java#L671) | 세션 정보 | — |
| [Settings:29](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Settings.java#L29) | 설정 | — |
| [Settings:35](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Settings.java#L35) | 일반 설정 | — |
| [Settings:44](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Settings.java#L44) | 글꼴 | — |
| [Settings:45](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Settings.java#L45) | 테마 | — |
| [Settings:46](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Settings.java#L46) | 앱 아이콘 | — |
| [Settings:47](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Settings.java#L47) | 채팅창 | — |
| [Settings:117](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Settings.java#L117) | 일반 옵션 | — |
| [Settings:275](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Settings.java#L275) | 모델 및 추론 수준 | SHEET |
| [Settings:429](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Settings.java#L429) | 프록시 및 패키지 저장소 | — |
| [Settings:497](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Settings.java#L497) | 대화 세션 | — |
| [Settings:579](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Settings.java#L579) | 기억문서 | — |
| [Settings:723](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Settings.java#L723) | Dynamic title | — |
| [SkillLibrary:89](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/SkillLibrary.java#L89) | Dynamic title | — |
| [SkillLibrary:121](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/SkillLibrary.java#L121) | name (dynamic) | — |
| [SkillLibrary:462](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/SkillLibrary.java#L462) | 선택한 도구 {count}개 | COMPACT |
| [SkillLibrary:589](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/SkillLibrary.java#L589) | Dynamic title | — |
| [SkillLibrary:596](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/SkillLibrary.java#L596) | 스킬 최적화 | — |
| [Tools:27](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Tools.java#L27) | 스킬 라이브러리 | — |
| [Tools:84](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Tools.java#L84) | 스킬 추가 | COMPACT |
| [Tools:178](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Tools.java#L178) | 스킬 검토 | — |
| [Tools:244](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Tools.java#L244) | 새 스킬 작성 / name (dynamic) | — |
| [Tools:256](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Tools.java#L256) | 파일 추가 | — |
| [Tools:376](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Tools.java#L376) | name (dynamic) | — |
| [Tools:533](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Tools.java#L533) | Dynamic title | — |
| [Tools:549](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Tools.java#L549) | Dynamic title (dynamic) | — |
| [Tools:632](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Tools.java#L632) | Gateway SDK | — |
| [Tools:698](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Tools.java#L698) | Dynamic title | — |
| [Tools:779](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Tools.java#L779) | Secret 및 Key | — |
| [Tools:786](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Tools.java#L786) | Task Runner | — |
| [Tools:788](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Tools.java#L788) | 상태 보기 | — |
| [Tools:794](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Tools.java#L794) | 접속 채널 | — |
| [Tools:803](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Tools.java#L803) | 폴더별 용량 | — |
| [Tools:836](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Tools.java#L836) | /workspace/ (dynamic) | — |
| [Tools:863](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Tools.java#L863) | Dynamic title | — |
| [Tools:968](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Tools.java#L968) | Tool Runner | — |
| [Transcript:813](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/Transcript.java#L813) | 실행 결과 | — |
| [VaultSettings:44](../MaruiAndroidNative/app/src/main/java/kr/marui/chat/VaultSettings.java#L44) | Protected page | COMPACT |

## Implementation log

- Phase 1 · F02/F05/F10, G01/G06/G07, H01/H09, I02–I05/I08/I10, J02/J13, K03/K11. Updated request shapes and read-back. Calendar, feedback, language and vault server fixtures passed (21). WPF cross-build passed. Test live consent, stale revisions, failure recovery and protected entry on Windows. Existing agent tools and instructions remain unchanged.

- Phase 2 · A01, B02/B05/B07. Replaced desktop message boxes with scrollable theme dialogs, aligned login labels, restored the missing error text and 14 icons. Cross-build passed. Check keyboard focus, high DPI and narrow windows on device.

- Phase 3 · D01–D03/D06–D10/D14, E03/E05. Added three Android shortcuts, per-key labels, quota display, session fork, queue commands, attachment folding and follow-up editing. Previous favorite text remains readable. WPF cross-build passed. Verify live quotas, queued turns and IME input.

- Phase 4 · C01/C08–C10, K04–K08. Matched Android aspect ratio, tag save versus membership apply, sent and received tabs, admin profile link and shared roles. Added overlay tests. Cross-build passed. Two-account verification is pending.

- Phase 5 · D16–D17, F02–F06/F08–F11. Added plan review, job questions and results, expired link review, per-action input validation, revision-aware card state and separate downloads. Cross-build passed. Live card execution, capture exclusion and external writes remain unverified.

- Phase 6 · B06–B12, G02–G05/G08–G09. Added RGB editing, live card settings, attachment limits, operator network controls, storage cleanup and Markdown preview before editing. Added range and inheritance tests. Cross-build passed. Verify physical display scales and saves on a disposable account.

- Phase 7 · J01–J16, K01–K03. Added skill catalog, imports, source edits, defaults, version restore, vault fields, links, usage and runner files. Added WPF navigation fixtures. Cross-build and 88 library, runner and schedule server tests passed. Phase 9 adds batch defaults, verification and manual tool execution. Full diagnostic workflows still need coverage.

- Phase 8 · H01–H09, I01–I10. Implemented schedule editing, manual commands, execution records, preferences, calendar scope and overlap confirmation, inbox paging and logout cleanup. Added a WPF overview fixture. Cross-build passed. Direct tool execution, redelivery and real notifications still require controlled testing.

- Phase 9 · W01–W05, J04–J05. Added monitor-aware placement, keyboard access, first-use confirmation and batch tool actions. Local .NET tests passed (72), the Windows test project cross-built with the existing DPI warning, and the guide test passed. See PR checks for the final installer. No changes to agent instructions or tool definitions.
