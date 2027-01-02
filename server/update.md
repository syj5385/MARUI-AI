# LLM Server 업데이트

변경한 내용을 작업일 기준 한국 시각(KST)으로 기록합니다. 가장 최근 날짜를 위에 두고, 같은 날짜의 변경은 해당 날짜 아래에 추가합니다.

## 2027-01-03 (KST)

### 스마트폰 예약 수정

- Android 일반 대화에서 활성 예약의 이름, 시각, 반복, 결과 알림, AI 검토 목표를 변경할 수 있습니다. 휴대폰에서 조회를 허용한 뒤 변경 전후를 확인하고 저장합니다. 기존 예약 ID와 대화 연결을 유지합니다.
- 같은 요청에서 최대 8건을 수정하며 저장이 확인되지 않은 항목은 자동 재시도하지 않습니다. Gateway와 Android 앱을 함께 업데이트해야 합니다.

### 폴드폰 설정 화면

- 펼친 화면에서 왼쪽 목록을 눌러 오른쪽 설정을 전환합니다. 접거나 펼칠 때 선택한 항목을 유지합니다. 웹과 Windows도 같은 창 크기 기준을 사용합니다.

## 2027-01-02 (KST)

### Android phone schedule threads

- Store the creating turn with each local result. Attach successes and failures to the root topic, including follow-ups and older pages. Restore existing links by exact account, session and schedule ID when the schedule remains available. Keep unresolved results visible separately.
- Updated Android help, the web guide and mobile_contract.py for both phone scheduling paths. SYSTEM.md already prohibits duplicate delivery. No changes to personal instructions, bootstrap, execution, permissions or Gateway delivery.
- Reproduced a detached result on 1146735. Offline Gradle :app:testDebugUnitTest passed 27 cases across ScheduleCardsTest, IntentTimelineTest, MobilePolicyTest and ConversationTest. pytest -q tests/test_mobile.py tests/test_phone_automation.py passed 46 cases. Checked migration SQL with synthetic SQLite rows. No physical SQLCipher upgrade or live schedule was run. Other clients cannot access the Android inbox.

### 스마트폰 예약의 신규 입력과 실패 사유

- 승인된 신규 입력은 필수값이 갖춰진 건부터 검증과 재조회가 가능한 전용 도구를 사용하도록 실행 안내를 변경했습니다.
- 예약 결과에 알려진 오류 코드와 사유를 함께 표시합니다. 도구의 임의 응답 문구는 노출하지 않으며 저장 여부가 불명확하면 재실행 금지 안내를 유지합니다.

## 2027-01-01 (KST)

### Development reports in the original question

- Place each report below its development card, retain previous attempts on resume and avoid duplicate timeline entries.
- Show **수정 완료 · 검증 필요** with a Korean reason for completed edits awaiting validation. Keep publication blocked.

### Development models and detailed reports

Choose model and effort per development stage in General Settings or in chat. New attempts use the latest settings, while running attempts keep their initial choices. The original conversation receives a detailed report in addition to the live card summary.

### Live development cards

Marui Developer now opens one live card on the request. Follow reported stages and test counts, inspect history, confirm cancellation and open a verified PR. The same card restores current state after reopening the chat.

### External jobs in private conversations

Register pull workers with separate credentials and allowed task kinds. Start, inspect, cancel and explicitly resume tasks from their original conversation. Gateway records progress, rejects stale attempts and sends one result per completed attempt. Interrupted jobs remain stopped until reviewed. See [the API guide](docs/external-jobs.md).

### Phone automation

Keep existing schedules and prior claims. Carry receipt time and app source into action decisions, constrain tool arguments before reading records and recheck permissions at dispatch. Track lookup failures, confirmed writes and uncertain outcomes per record.

Updated SYSTEM.md, the phone schedule tool description and the plan, extraction and decision prompts. No changes to personal instructions, AGENTS.md or BOOTSTRAP.md were needed. The focused suite passed 103 cases including signed requests, simulated tool results, migration, restart and key rotation. Live phone delivery and external writes remain unverified. The model interprets the goal and classifies read and write operations. The Gateway checks the resulting scope and current grants.

## 2026-12-31 (KST)

### Visualization card covers

Unopened cards have a white background, a black border, a poster icon, the title and a lower-right 열기 button. The date uses the reply completion time in Korea, falling back to the request time when available. Cards still load on demand.

Chromium checked narrow and wide layouts, both chat styles, theme changes, full-screen return and input retention. Android PreviewTest and LiveProgressTest passed. The Windows app and WPF tests compiled on macOS. Windows runtime and physical device checks remain unverified. Agent instructions and tools are unchanged.

### Expanded request chips

Expanded requests use 20% larger text and show up to five lines. Scroll inside the chip to read longer requests. The summary and follow-up questions are unchanged.

Chromium verified short and long requests at 393, 740 and 1280 px, all presets and two line spacings. Android IntentTimelineTest passed. The Windows app and WPF tests compiled on macOS. Windows runtime and physical device checks remain unverified. Agent instructions and tools are unchanged.

### Memo card input focus

The shared HTML preview draws the focus outline inside text, date and select fields so narrow forms keep both sides visible. Button focus is unchanged.

Chromium checked the web sandbox and Android and Windows preview templates at 280 and 844 px in light and dark modes. The Gateway inline preview test passed. Native devices were not tested. Agent instructions and tools are unchanged.

### Restore the left timeline

Web, Android and Windows show the left timeline and the follow-up line again. Select the summary to collapse (＋) or expand (−) replies. Chips and messages keep the narrower right margin.

Chromium verified the marker transitions and asymmetric spacing across five viewport sizes and all theme presets. Native UI tests now check the left line and right margin. Physical devices were not tested. Agent instructions and tools are unchanged.

### Timeline spacing

Web, Android and Windows now align request chips, follow-ups and replies at the former line position. The vertical lines and plus/minus indicators are gone. Select the summary to toggle replies or the arrow to read the original request.

Chromium passed the layout check across five viewport sizes and all theme presets. Ten intent chip tests passed. Android unit tests, build and lint passed in CI. The Windows view test now checks that the follow-up has no vertical border and aligns with the chip. Device checks were unavailable locally. The change affects presentation only. Agent instructions and tool descriptions remain unchanged.

### Claude 모델 버전 선택

설정과 새 대화에서 계정별로 조회한 Claude 모델의 계열과 버전을 함께 표시합니다. 선택한 ID로 요청하며 응답의 토큰 사용량에서 실제 보고된 모델을 확인할 수 있습니다. 기존 대화의 모델 설정은 유지됩니다.

### 시각화 카드 열기

- 시각화 카드는 처음에 생성 중과 같은 크기와 테마 색상의 사각형 안에 이름과 ‘열기’만 표시합니다. ‘열기’를 누르면 대화 안에서 본문을 볼 수 있습니다. 오른쪽 위 ‘펼치기’로 바로 크게 볼 수도 있습니다. 큰 화면을 닫으면 이전 상태로 돌아갑니다. 열어 둔 상태는 현재 대화방을 나가면 초기화됩니다. 보안 입력, 승인 요청과 실시간 영상은 기존 방식으로 표시합니다.

### SDK 추가와 이후 실행을 한 번에 승인

- 일반 대화에서 AI가 스킬을 수정하거나 복원하면서 도구에 SDK 작업을 추가하면 기존 수정 승인 여부와 관계없이 추가 항목이 표시됩니다. **수정 및 이후 실행 허용**을 누르면 검증과 저장에 성공한 해당 도구의 이후 실행도 자동 승인됩니다. 승인만으로 도구가 실행되지는 않습니다. 다른 SDK 작업을 추가하면 다시 확인합니다. 비활성 상태, 채널 제한, 패키지 설치와 계정 확인은 유지됩니다.
- 웹·Android·Windows의 승인 카드에 적용했습니다. 거절, 검증 실패 또는 승인 대기 중 설정 변경 시 새 실행 승인을 저장하지 않습니다.

### 선택형 질문의 제출과 표시

- Windows에서 둥근 선택 표시를 사용합니다. 답변이 접수되면 질문 카드를 닫고 다시 열어도 이미 답한 카드는 표시하지 않습니다.
- 웹과 Android 및 Windows 개인 일반 대화에서 새로 제출하는 선택 항목은 모델에 전달하되 내 말풍선에는 직접 작성한 추가 의견만 표시합니다. 기존 대화 원문은 그대로 유지됩니다.

### 스킬의 일반 기억문서 접근

- 개인 일반 대화에서 기존·신규 설치 스킬에 선언된 목록 조회, 읽기, 폴더·파일 생성, 추가, 수정, 삭제를 별도 기억문서 승인 없이 실행합니다. 경로별 제한과 변경 후 재승인, 키 관리의 권한 화면을 제거했습니다. 검색 제외 폴더도 대상입니다.
- 키와 세션 격리, 도구 버전 및 선언 검사, 지침 파일 보호, 수정·삭제 버전 확인, 중복 제출 방지와 변경 이력을 유지합니다.

### Android 화면 테스트의 업데이트 확인 격리

- Robolectric에서 앱 시작 시 실제 릴리스에 따라 업데이트 안내가 나타나지 않도록 기본 응답을 고정했습니다. 전용 업데이트 테스트와 배포 앱의 GitHub Release·Gateway 조회는 유지합니다.

### Windows 시각화 카드 입력 포커스

- WebView2가 처리한 왼쪽 클릭으로 상위 스크롤 영역이 포커스를 가져가지 않도록 했습니다. 펼친 창은 원래 채팅 창을 비활성화하지 않고 기존 카드 문서를 사용합니다.
- WPF 클릭 전달 회귀 테스트를 추가했습니다. Chromium 예제 카드에서 기본 크기와 펼친 크기의 한글 입력과 날짜 선택을 확인했습니다. 사용자 카드와 Windows 실기기 입력은 확인하지 못했습니다. Gateway와 모델 도구 사용 규칙은 그대로입니다.

### Load older messages on demand

- Web, Android native and Windows native fetch the latest 30 turns or 30 complete topics in one history request. The next page is bound to the reader, session, display mode and initial upper ordinal. Running turns still arrive through session state. Older clients can continue using offsets.
- The display endpoint does not change message storage, inference, context boundaries, model tools or personal instructions. The separate smart-home assistant keeps a local conversation and does not page this endpoint.
- Tested paging, concurrent additions, scope checks, secure continuations and context preservation. Chromium covered both layouts at two widths. Android unit tests covered position retention. Windows Core tests and WPF cross-compilation passed. Physical devices, Windows desktop scrolling and delayed media resizing remain unverified.

### Native updates from GitHub Releases

- Fixed the macOS Bash 3.2 empty-array failure in PR #99 by passing the installer directory directly to the metadata signer. The release workflow now attaches separate Android and signed Windows manifests, including on joint releases.
- Android prefers GitHub and retains the Gateway fallback. Windows checks GitHub only. Removed Windows Gateway publication and update routes. Existing Windows users need a one-time manual installation. No model instructions, tools or personal guidance changed.
- Checked release argument handling, API selection, fallback and integrity tests, Android debug builds and Windows cross-compilation. Production publication, on-device installation and Windows restart remain unverified.

### Trusted skill access to memory documents

- Added opt-in trust for an entire installed skill. Its declared list, read, mkdir, create and append operations can use ordinary memory folders. Existing scoped grants remain limited. User instructions and protected paths are unchanged.
- Added separate update and delete prompts to web, Android and Windows chat. Each supports one-time consent, saved consent or cancellation. Skill edits clear permissions, including when earlier code is restored. Updated SYSTEM.md, SDK descriptions, developer guidance and guides.
- Exercised synthetic card submission, cancellation, repeated decisions, key isolation and edited skills without production data.

- Fix Windows card theme payloads, preserve active form focus during transcript refresh and provide an isolated date picker fallback. Improve chat input outlines across all eleven Windows themes. Tested inline and expanded synthetic forms in Chromium. The reported card and Windows WebView2 runtime remain unverified.

- Add opt-in Windows tray updates with signed Gateway manifests, six-hour background checks and a NEW badge. Keep keyboard focus after sending in threads. Select text across Android answer paragraphs and tables with touch or a mouse.
- Verified Android native unit tests, lint and debug build, Marui Kotlin compilation, browser keyboard focus and selection at three widths, Windows Core tests, WPF cross-compilation, Gateway routes and test-key signature interoperability. Physical Bluetooth input, Windows installation and restart, and production release publication require runtime verification. No model tool or chat instruction changes are required for local input and tray controls.

### Long-term memory search folders

- Include custom Markdown folders in model selection and outline reads by default. Preserve daily journal and core document behavior. Respect per-key exclusions in candidate ranking, cached selections, model list and search. Direct access and tool grants remain independent.
- Add 장기기억 검색 폴더 under 개인화 Rule on web, Android and Windows. An excluded parent masks existing and future subfolders while preserving each child's setting. Updated SYSTEM.md, the Markdown contract and guides without rewriting personal documents.
- Tested nested exclusions, re-enabling, new and legacy key isolation, large catalogs, stale selections and direct access using synthetic data. No live model or production key was used.

### Folder grants and memory deletion

- Allow recursive per-operation grants such as `meetings/` for private library tools. Create files with initial content and missing parents. Support empty folders through mkdir in general chat and the SDK. Show empty folders in the document tree. Existing exact grants stay exact.
- Add single-document SDK deletion with separate authorization, revision checks, history and duplicate submission protection. No folder deletion. Updated SYSTEM.md, live authoring and Markdown contracts, the SDK catalog and guides. Personal instructions remain unchanged.
- Exercise synthetic card submission, isolation, deletion, retry and empty folder discovery. No production documents or live model calls used.

- Add opt-in Android SMS and notification automation through chat. Confirm on the phone, extract minimal facts, apply scheduled tool permissions and suppress duplicate record dispatch. Manual runs and existing reviews stay read-only.
- Updated SYSTEM.md, the scheduling guide and the signed schedule_tools description. Reviewed AGENTS.md and BOOTSTRAP.md and left personal and session guidance unchanged. Tested signed chat registration, a two-call queue flow, five-call limit, permission revocation, privacy checks, lost responses and duplicate suppression with synthetic records and simulated model and runner responses. Android unit tests cover proposal and recovery. A physical device, live model and external writes remain unverified.

### Knowledge SDK and Windows skill details

- Registered tools can list, read, create, append and update explicitly granted knowledge documents in private general chats. Key administrators control grants by tool version, file and operation. Card retries return the original receipt. Existing personal instructions are preserved.
- Windows skill details align file and export rows, move file actions into the detail view and keep save and delete in the footer.

### Per-key Tool Runner memory

- Existing and new keys default to 1 GiB per job. Administrators can select 1, 2 or 3 GiB at issue or edit. The controller captures this value when a job acquires its slot. Reduced headroom can lower concurrency. Ubuntu RAM and ongoing jobs are independent.
- Tool descriptions reflect the configured limit. The runtime SDK reports the admitted limit. Updated shared guidance without editing user-owned instructions.
- Synthetic key UI and API checks cover persistence and rejection of invalid values. Disposable offline containers reported the expected cgroup limits for all three sizes. No production keys or live jobs were modified.

### Thread attachments and editor focus

- The web, Android and Windows timeline reply fields have an attachment menu and independent attachment drafts. A reply uses the existing chat upload API and retains its parent. File-only messages use the same prompt as a new topic.
- Background response updates preserve the active editor and selection. No changes to model instructions, execution permissions or Gateway storage.
- Synthetic tests cover thread isolation, attachment removal, retries, selection and history. Physical keyboard composition and native system file pickers still need device checks.

### Session pins, line spacing, mouse wheels and tool approvals

- All clients post an explicit boolean to /v1/sessions/{session_id}/pin with the existing session edit checks. Older servers can use PATCH after a missing or unsupported route. A 403 is never retried. Synthetic sessions covered cookie clients, origin rejection, membership, shared conversations and unpinning. The reported bare HTTP 403 could not be reproduced on the local Gateway.
- Each client saves separate line spacing percentages for AI and user text. Android accumulates small mouse wheel events in chat and scrolling menus. Windows exposes eligible tool and vault automatic decisions separately and keeps temporary credentials single-use.
- The Gateway's existing tool approval policy and model instructions are unchanged. Synthetic sessions and UI fixtures were used. No production approvals, credentials or physical Bluetooth devices were used.

### Windows switch and calendar colors

- Common and settings switches share neutral tracks and knobs. Today and the selected calendar date use whichever of white and black gives higher contrast. Hover keeps the date fill intact. The Today action also uses a readable accent against the calendar surface.
- Contrast tests cover all eleven themes, custom accents and 256 gray levels. Synthetic WPF fixtures check both switch templates and highlighted dates. No model or tool changes.

### Windows answer selection and table wrapping

- AI answer tables share the available document width and wrap cell text on resize. WPF tests compare Korean descriptions and unbroken identifiers at 320, 900 and 390 DIP.

- A single read-only document supports continuous selection through a response. Dragging near the viewport edge scrolls the chat. Selection copy emits Markdown text. The existing full answer and code-only buttons remain available.
- Selection tests cover partial text, formatting, tables, code fences and streamed additions. Only synthetic content is used. No changes to the Gateway, model or tool instructions.

### Windows parent navigation and timeline spacing

- Settings Back goes up one menu level and skips sibling selections. Forward restores the child. The new topic button shares the bottom composer row, outside the scrolling timeline.
- Scheduled result cards use a black outline in all themes and bold titles for unread notifications. Tray notifications and model instructions are unchanged.
- WPF fixtures exercise split navigation, narrow and wide thread geometry, and both read states without production data.

### Secure approval menus and wide settings

- Web secure forms reserve space for dropdowns above the footer. Android limits the inline popup to available screen space and keeps the list scrollable. Windows secure account links now share the settings policy selector and default to manual approval. Temporary inputs are unchanged.
- The web and Windows split settings menus leave room for the scrollbar. The Windows new conversation button uses an outlined theme color with a left icon and centered label.
- Tests use synthetic controls and accounts. No production credentials or approval policies were changed. Model and tool instructions are unchanged.

### Timeline continuations and live progress

- Web, Android and Windows keep secure input continuations under the original topic. The Gateway resolves earlier card and plan links on read, including existing history. Clarification replies retain the topic and follow-up requests have a thicker accent line.
- Windows shows the Marui header, animated activity dots, elapsed time and one current stage. Live controls disappear on completion. The UI re-reads the session after secure delivery without retrying credentials.
- Synthetic tests cover permanent and temporary inputs, plan cards, history, pending runs and thread rendering. No changes to model instructions, permissions or secret storage. Physical devices and production credentials were not used.

### Settings, conversation layout and shared improvements

- Web, native Android and Windows use 개인화 Rule and compact vault cards. Skills and SDK functions share grouped lists with row dividers. The improvement board shows titles and lets any authenticated key edit or delete a shared entry. Existing content is preserved with a generated title.
- Windows opens top-level files directly and adds mouse navigation in settings. Updated schedule filters, theme controls, runner storage, friend requests and shared conversations. Removed the speech expander from schedule management. Messages show Korean dates and times and vertical wheel input reaches the transcript.
- Existing permission documents still govern tool approvals and external memory. No agent tools, model instructions or per-key documents were changed. The board uses authenticated Gateway endpoints and preserves browser origin checks.

### Windows tray menu recovery

- Handle right-button release directly, keep only the latest popup and allow Explorer to finish transferring focus before dismissing the menu. Retry one failed open and cancel stale work on exit.
- Re-register the icon after resume, unlock or remote reconnection. Check repeated menu opens, hidden-window use, Escape, icon re-registration and a simulated failure on the Windows runner.
- This Windows-only change leaves the Gateway, Android, web, model instructions and tools unchanged.

### Windows 11 main window frame

- Use the Windows 11 desktop compositor for the main window border, corners and shadow. Remove the overlapping WPF frame and custom clipping region. Keep the app title bar, buttons and theme.
- This Windows-only change preserves all Gateway contracts and agent instructions.

### Windows input, notifications and settings checks

- Guard the main and follow-up editors during text composition. Reposition visible tray cards when the main window moves or changes DPI.
- Save notification switches and committed quiet hours automatically. Keep pending edits through errors and preserve the latest shared settings on retry.
- Exercise split-view navigation, maintenance cancellation, synthetic composition events and available Windows displays. Physical Korean keyboards and mixed-DPI hardware require separate verification. Gateway contracts, model guidance and tools are unchanged.

### Full-screen attachment previews in intent chips

- Increased chip filenames by 10% and added bold weight to the existing underline on web, native Android and Windows. Selecting a filename opens a viewer. Messenger, follow-up and card downloads are unchanged.
- Added an opt-in preview response to the existing session upload route. It checks membership, serves PDF and audio, shows the first stored video frame and uses the restricted reader for document text and archive listings. Text is limited to 250,000 characters. Opaque files do not trigger downloads.
- Checked access isolation, original downloads, PDF and text responses, document and archive previews, Chromium at four widths, Android tests, lint and debug assembly, and Windows cross-compilation. Physical devices and built-in browser PDF rendering were not tested. Reviewed agent guidance and tools. No model, prompt, key or session instruction changes were needed.

### Windows phase 7 · Verify settings flows and protect concurrent changes

- Settings keep edited notification values available for retry. Saving merges edited fields into the latest settings. Vault search shows compact rows with account-specific edit and delete actions.
- Windows-only changes. Existing model instructions, tools and Gateway contracts are unchanged.

### Windows phase 8 · Align chat attachments and preserve preview state

- Up to three draft files stay visible. For larger drafts use the +N button to see the rest. A single 첨부 파일 button expands downloads below each visualization. Duplicate names show their order. Chip editing and chat renaming use themed dialogs.
- Windows-only changes. Existing model instructions, tools and Gateway contracts are unchanged.

### Windows phase 9 · Improve monitor-aware tray placement and desktop navigation

- Tray notifications follow the main window monitor. Use arrow keys and Home or End in the tray menu. Dialogs use the owner display for sizing.
- Windows-only changes. Existing model instructions, tools and Gateway contracts are unchanged.

### Windows phase 10 · Align display controls, preview tiles and runner status

- Group the three bundled licenses under 글꼴 라이선스. Match the Android font sample and draw one segment per execution slot, up to 720 segments.

- Adjust card width in 1% steps and preview card text and chip colors. Choose a theme by keyboard or mouse. Combine SDK category buttons with search. Tool Runner separates slot usage and queue statistics. The attachment limit saves on slider release and rolls back on failure.
- Windows-only changes. Existing model instructions, tools and Gateway contracts are unchanged.

### Windows settings detail pages

- The skill library now has a single tab strip, file previews, review pages and SDK search. Schedule forms use a fixed save footer. Shared alert settings save together, while PC reception stays local. Calendar, inbox, feedback and most settings confirmations stay in the app.
- General settings use the available model effort levels. Storage distinguishes file cleanup from deletion. Screen checks use synthetic data on the Windows runner. No server, model prompt or agent tool behavior changed.

### Windows settings navigation and management

- Settings adapt at 640 DIPs. Task Runner separates status, files and usage. Tool Runner displays slot availability and queue age. Secret 및 Key separates credentials, connections and usage with in-panel editors.
- These changes use existing Gateway contracts. Model guidance and tool descriptions are unchanged.

### Intent chip filenames and shared chat notes

- Halved filename text inside expanded request chips on web, native Android and Windows. The file order, underlines, save actions, messenger messages and follow-up sizes are unchanged.
- Removed the model note and its space below the shared chat composer on web and native Android. Model permissions, Silent mode and delivery errors are unchanged.
- Checked both layouts, file confirmation and shared chat permissions in Chromium at four widths and two font sizes. Added native regression tests. Physical devices were not tested. No changes to model instructions, tools or Gateway data.

### Scroll the top bar with the conversation

- Fixed a web case where the messenger editor folded during Page Up and the bar stayed hidden. Verified Page Up, Page Down, wheel input, focus, automatic scrolling and conversation changes in both formats at four viewport sizes. No changes to native clients or agent behavior.

- Web, native Android and Windows hide the bar by the distance scrolled and reveal it on reversal. Automatic bottom following keeps the controls available. The pinned request chip tracks the visible edge of the header. Windows also reveals the shared bar when the pointer reaches the top edge.
- Checked both chat formats at four Chromium viewport sizes. Android touch tests, debug build and lint passed. Windows view tests and the client compiled on macOS. Physical touch devices remain untested. No changes to model instructions, tools, Gateway or stored sessions.

### Sent files in the conversation

- Web, Android and Windows show sent files in upload order as underlined names below the original request. Expanding the request reveals the names at twice its text size. Folding the answer is independent.
- Composer previews, assistant downloads, Gateway APIs and model instructions are unchanged.

## 2026-12-30 (KST)

### Choose a format for each new conversation

- Web, native Android and Windows open a two-tile picker from ＋ 새 대화 시작. Windows Ctrl+N uses the same picker. Cancel keeps the drawer and draft. Settings retain card sizing controls.
- The Gateway validates optional `chat_style` on session creation. The first send stores the choice. Reopening, forking and restarting retain it. Older rows remain nullable so their previous device preference still works. Shared conversations stay in messenger view. The existing timeline request flags, permission checks, model instructions and tools are unchanged.
- Tested migration, reopening, isolation and replay. Checked the web dialog on five viewport sizes with a simulated Gateway. All Android unit tests, lint and debug build passed. Verified the rendered picker, cancellation, first send and restoration. Windows app and WPF tests for both tiles and first send compiled on macOS. Physical device checks remain outstanding. No live user messages or production deployments were used.

### Embedded Windows settings and conversation details

- Open settings inside the main window. The drawer button fits its icon and label. Windows follows the Android settings width breakpoint.
- Follow-up questions use a bold selectable body and separate author, time and copy row. Expand the token summary in place to inspect usage. Prefer turn totals, fall back to main and auxiliary usage, and keep unknown cache values explicit.
- Gateway behavior, model instructions and tool definitions are unchanged.

### Intent tag alignment and colors

- Center inline tags on the summary in chat and the edit preview. Android now counts vertical spacing only between tag rows.
- Web, Android and Windows use mint (#D6EFE6 with #205F50 text) and lavender (#E9E3FA with #58428C text) regardless of the chat theme. Session folder colors and custom chip backgrounds are unchanged.
- Checked the inline centers and colors in Chromium across 11 themes, two chip backgrounds and four viewport widths. Android unit tests, debug build and lint passed. Windows app and view tests compiled on macOS. Physical devices were not checked. No model, tool or Gateway changes.

### Marui reply headers

- Web and native Android show the Windows cat logo and 마루이 above live and saved replies. The header follows the answer when a topic is collapsed. Sender labels and copy actions remain separate from the header.
- Checked Original and intent views in Chromium at 320, 390, 844 and 1280 pixels. All Android unit tests, the debug build and lint passed, including coverage for recycled rows, follow-ups and folded replies. The 19 server theme and intent tests passed. No physical device was tested. No changes to Windows, model instructions, tools or stored messages.

### Responsive intent tags on web, Android and Windows

- Keep all tags between the untrimmed summary and the timestamp when they fit. Move the entire group below the summary when space runs out. The edit preview follows the same rule.
- Checked short and long summaries in Chromium at 320, 390, 844 and 1280 pixels, including card width and font changes. Added Android and Windows tests for wide, narrow and restored widths. Physical device testing remains outstanding. No model instructions, tool definitions or Gateway data changed.

### Compact intent chips on web, Android and Windows

- Keep the summary, time and arrow on one line. Show tags only when present. Tap the summary to toggle replies and the arrow to toggle the smaller original text and plain action icons.
- Checked both toggles and tag placement in Chromium at widths of 320, 390, 844 and 1280 pixels. Ran Android timeline and server update tests under Robolectric, built the debug APK and passed eight server intent tests. Physical Android devices were not tested. Model instructions and tool contracts are unchanged.
- Windows uses the same layout in chat and the edit preview. The summary and arrow are separate keyboard controls. All 72 cross-platform tests passed. The Windows app and WPF view tests compiled on macOS. Running the view tests requires Windows.

### Windows conversation, settings and scheduling updates

- Aligned dialog styling, home shortcuts, friend requests, tag editing, font ranges, quota display and keyboard access with the Android workflow. The desktop app restores a reachable window position when a display is removed.
- Added memory preview, storage management, skill and credential views, runner files, card controls, scheduling and calendar editing. These use existing Gateway APIs. Approval, server permissions and revision checks still apply.
- See the Windows UI comparison for remaining device and integration checks. No changes to model instructions, tool definitions, Gateway execution or Android code.

### Windows first setup, intent chip editing and draft recovery

- Matched the existing Gateway setup and intent chip contracts. Shared conversations hide personal setup. Chip editing checks title length and two separate keyword fields.
- Added confirmation before overwriting a draft and recovery after failed sends. Check uncertain delivery before retrying. No Gateway, Android, agent instruction or tool changes.

### Windows tray notification cards

- Replaced Windows toast delivery with rounded WPF cards that follow the active theme and open without taking focus. Click to open the target conversation or result. Dismissal, timeout and logout do not navigate.
- The same presenter handles test notifications. It queues overflow, ignores duplicate IDs while pending and clears the queue when notifications stop. Cards are not recorded in Windows Notification Center.
- Kept the Gateway feed, sound flag and account-specific cursor. No changes to agent guidance, tools, Android or server notification policy.
- Checked 64 local tests and the win-x64 build. Added Windows UI coverage for theme updates, stacking, dismissal, cleanup and click targets. Physical multi-monitor and live notification delivery checks remain outstanding.

### Windows replies, session list and selection menus

- Read saved answers from message.content, consume message.delta events, and retrieve the final turn after streaming. History loads all pages and merges pending turns by ID. Network recovery reads status without replaying user messages.
- Match Android session grouping, active rows, pinned timestamps, tag folders, friend conversations, action icons and pagination. Preserve legacy local memberships and save tag colors and names by server and key.
- Use rounded WPF templates for app dropdowns and action menus, with theme resources for selections and hover states.
- The isolated Windows test host could not load the application entry point's XAML. The app and test now load the same AppResources.xaml dictionary. All 65 Windows tests passed, including the WPF check for saved, streaming and completed answers, tag folders, pinned sessions and rounded menus. Startup, resizing and installer packaging also passed. Live Windows account testing and device-by-device visual comparison remain unverified.
- The Android reference and Gateway protocol are unchanged. Agent instructions, tools and permissions require no changes.

### Intent timeline margins and Windows focus

- Web, native Android and Windows reserve the same space on the right as the topic marker on the left. Follow-ups reuse the parent column. Original chat layout is unchanged.
- Windows uses a keyboard focus adorner for icon and text buttons. A mouse press changes opacity without adding a persistent border or shifting content.
- Verified web geometry at 320, 390, 740 and 1280 CSS pixels with 16 and 22 px base fonts. Checked Android layout and row reuse in Robolectric, built the debug APK, and passed 58 .NET tests with a win-x64 publish. Physical Android screens and Windows mouse and Tab interaction still need visual confirmation.
- The change affects presentation only. Gateway instructions, agent guidance, tool descriptions and permissions are unchanged.

### Windows Gateway certificate selection

- New logins use Windows trust by default. The user can select one public CA or the original bundled root. The selection is stored with the successful login under DPAPI. Editing the address resets the selection and logout clears the saved credential.
- Replaced the manual chain fallback with .NET TLS chain policy for HTTP and streaming. The Windows trust store is unchanged. Server identity, validity and chain checks remain required.
- Verified 53 .NET tests including temporary HTTPS servers with direct and intermediate issuers, untrusted roots, expired certificates and hostname mismatches. Published win-x64 locally. A macOS .NET probe of the original deployment reported a name mismatch despite OpenSSL verification. The separate deployment, Windows file picker and automatic login with a real key remain untested.
- Windows-only login change. Android, Gateway behavior, agent guidance, tools and permissions are unchanged.

### Windows chat and responsive window

- Reused Android icon paths and theme values in WPF. Added rounded restored windows, overlay scroll indicators, responsive panels, sticky topic headers and a foldable topic editor. The chip background is stored independently of the theme.
- Streaming text updates only the current Markdown answer and follows the end while the reader is there. WebView2 composition allows overlays above cards and reuses the live document for theme changes and expansion.
- Verified 44 .NET tests, 11 server guide and theme tests and self-contained win-x64 publishing on macOS. The build reports WFAC010 for the existing per-monitor DPI manifest. A Windows PR check is configured for startup and resizing. Sign-in, interactive card state, physical DPI changes and visual comparison still require Windows testing.
- The Android reference UI, Gateway, agent instructions, permissions and tool contracts are unchanged.

### Caddy proxy bypass and LAN binding

- Caddy bypasses forward proxies for Gateway and loopback. HTTPS now uses the same optional host binding as direct HTTP. The example site accepts localhost and the selected IPv4 address.
- Verified Compose resolution and HTTPS routing to a test upstream over loopback with a deliberately unreachable proxy. Physical LAN access and custom certificates remain untested. Agent permissions and tools are unchanged.

### Automatic AppArmor profile selection

- Setup and repair now select ABI 3.0 or 4.0 from the installed AppArmor parser. No manual edits are required on Ubuntu 22.04. The installer checks the temporary Gateway profile before replacing the installed file.
- Ubuntu 22.04 (3.0.4) and 24.04 (4.0.1) containers parsed the Gateway and Runner profiles. Host kernel enforcement and live inference were not tested. No changes to agent instructions, bootstrap files or tool permissions were required.

### Ubuntu deployment, shared workers and operator network settings

- Added optional CA and registry settings for builds, workers and runner jobs. The standalone Antigravity service now builds from the main Dockerfile.
- Key changes start or stop installed workers according to the combined grants of all active keys. Authentication volumes remain intact.
- Web and Android native operators can save a shared proxy and Python, Docker and npm endpoints. See [deployment instructions](docs/ubuntu-proxy.md) for timing and host requirements.

### 의도칩 접기와 펼치기

- 칩 위쪽에는 해시태그와 시간이, 아래에는 한 줄 제목이 표시됩니다. 왼쪽 ＋·−, 제목 또는 오른쪽 화살표를 누르면 전체 제목과 원문을 펼치거나 접을 수 있습니다. 펼친 칩 오른쪽 아래에 원문 복사, 다시 보내기, 편집 버튼이 나타납니다. 시간·해시태그·여백을 누르면 원문과 별개로 답변과 후속 대화를 접거나 펼칩니다. 기존 테마와 칩 배경색은 유지됩니다.

### 신규 키 첫 설정 카드 너비

- 웹에서 첫 설정 카드가 지나치게 좁아지던 문제를 수정했습니다. HTML 카드 너비 설정과 관계없이 대화창의 사용 가능한 너비를 최대 42rem까지 사용합니다.

### 네이티브 앱의 Gateway 서버 선택

- Windows와 Android 로그인 화면에 서버 주소 입력란을 추가하고 자동 로그인 설명 문구를 제거했습니다. 연결에 성공한 서버 주소와 키를 한 쌍으로 저장합니다. 이전 버전의 키는 기존 서버에서만 사용합니다.

### Windows 설치 파일 자동 게시

- Windows 앱을 변경해 main에 병합하면 GitHub Actions가 Windows 버전을 올리고 설치 EXE와 SHA-256 파일을 GitHub Releases에 게시합니다. Android도 함께 변경하면 같은 릴리스에서 두 앱을 받을 수 있습니다.

### Windows 네이티브 앱

- Windows용 마루이 채팅 앱과 설치 프로그램 빌드 절차를 추가했습니다. 의도칩과 편집 미리보기의 테두리, 주제 연결선과 후속 질문 세로선을 검은색으로 고정했습니다.

### 의도칩 테두리와 세로선

- 의도칩 둘레에 얇은 검은 테두리를 추가하고 주제 연결선과 후속 질문의 세로선을 검은색으로 고정했습니다. 선택한 배경색은 유지됩니다.

### 의도칩 배경색 직접 설정

- 설정 → 화면 및 테마 → 테마에서 의도칩 배경색을 별도로 고를 수 있습니다. 웹에서는 색상 선택기나 HEX 입력을, Android에서는 RGB 슬라이더나 HEX 입력을 사용합니다.
- 테마를 변경해도 선택한 배경색이 유지됩니다. 기본색은 연회색(`#F4F5F7`)입니다. 어두운 색을 선택하면 검은 제목 뒤에 밝은 바탕이 표시됩니다.

### Gateway 운영 규칙과 개인 지침 분리

- 일반 대화에서 공통 운영 규칙을 서버가 별도로 제공합니다. 새 키의 AGENTS.md에는 개인 지침만 저장합니다.
- 기존 키는 첫 기동 때 배포된 공통 문구를 분리합니다. 편집한 줄과 세션 지침을 보존하고 변경 전 원문은 문서 이력에 남깁니다.

### 화이트 테마와 의도칩

- 웹과 Android 네이티브 앱에 퓨어 화이트와 새 화이트 테마 10종을 적용했습니다. 시스템 설정과 삭제된 테마는 퓨어 화이트로 전환하며 저장한 포인트 색을 유지합니다.
- 의도칩 배경과 키워드에 선택한 색을 적용하고 제목을 검은색으로 바꿨습니다. 칩 좌우 여백을 넓혔습니다.
- 넓은 웹 화면에서 새 주제 입력창을 가운데로 옮기고 설정 메뉴의 스크롤바와 항목 사이에 여백을 두었습니다.

### English authoring guidance

New skill templates, built-in skill instructions, example guides and default memory headings use English. Existing user documents, exact source values and memory language settings are preserved.

### 9-9 스킬 개발 및 새 대화 재사용 종합 검증

- [종합 검증](docs/S99_VALIDATION.md)에서 개발 유형과 기존 기능 재사용 판단 10건, 새 대화 20건이 모두 기준을 충족했다. 새 대화의 평균 주 모델 호출은 9-6과 같은 2.2회였다. 운영 동작 변경은 없다.

### 9-8 스킬 개발 합성 시험 한도 안내 및 자동 보정 개선

- 도구 설명과 입력 규격 안내, 개발 요청 응답에 합성 시험 개수와 크기 한도를 표시합니다. 한도 초과 시 실제 개수와 바이트 수를 알려 주고 불필요한 자동 보정을 생략합니다.
- [검증 결과](docs/S98_VALIDATION.md)에서 두 스킬 모두 첫 제출에 등록됐습니다. 9-6 대비 평균 생성 시간은 125.48초에서 64.28초로 줄었습니다.

### 9-6 판정형 도구 작성 지침과 조건부 결과 안내

- 개발 도구가 신규 판정형 스킬에 상태·확정 여부·이유를 선언하도록 안내한다. 세 필드의 필수 선언과 타입이 일치하면 일반 대화에 결과 전달 지침을 붙인다.
- [검증 보고서](docs/S96_VALIDATION.md)에서 AI가 새로 만든 두 스킬과 새 대화 20건을 확인했다. 엄격한 전달 기준은 20건 모두 통과했고 평균 응답은 9-5보다 0.72초 늘었다.

### 9-5 스킬 결과 형식과 답변 지침 설계 검증

- [격리 실험](docs/S95_VALIDATION.md)에서 확정 여부·판단 사유·후속 조치를 전달했다. 9-4의 동일 20문항에서 별도의 대안 발주 수량을 덧붙인 답변이 4건에서 0건으로 줄었다. 운영에는 적용하지 않았다.

### 9-4 스킬 업무 규칙과 예외 처리 검증

- [검증 보고서](docs/S94_VALIDATION.md)에 두 실행형 스킬과 새 대화 20건의 결과를 기록했다. 실행 16건과 필수값 확인 4건은 기대와 일치했다. 최소 발주 및 보류 문항에서는 별도 계산 수량도 제시한 답변이 4건 있었다.

### 9-3 신규 스킬 생성과 새 대화 실행 검증

- 격리한 테스트 키에서 실행형 스킬 5개를 생성했다. 새 단일 요청 10건에서 기대한 도구 후보가 모두 전달됐고 9건은 실행, 1건은 직접 계산으로 정답을 반환했다. 복합 요청과 실행 금지 문항도 통과했다. [검증 결과](docs/S93_VALIDATION.md)

### 9-2 일반 대화의 짧은 도구 결과 반환

- 일반 대화에서 SDK를 사용하지 않는 연결 도구의 짧은 결과를 모델에 바로 전달합니다. 3초 안에 끝나지 않은 작업은 같은 ID로 계속 실행합니다. 첨부 파일과 16 KiB를 넘는 결과는 작업 카드에 남습니다.
- [실제 모델 비교와 회귀 검증](docs/S92_VALIDATION.md)에서 빠른 두 요청 모두 첫 답변에 결과를 받았습니다. 지연 작업을 포함한 세 요청의 평균 응답 시간은 1.24초 늘었습니다.

### 스킬 구현 유형 선택과 개발 지침 전달

- 기존 기능의 재사용과 명시적인 사용자 요구를 먼저 고려하고, 구현 유형과 등록 범위를 따로 선택하도록 개발 안내를 변경했습니다.
- 개발 도구의 상세 설명에서 선택 기준과 등록 방법을 앞에 두고, 긴 합성 테스트 및 자동 복구 규격은 requests의 test_contract에서 제공합니다.
- 기존 키에서는 배포 당시 기본 문구와 일치하는 개발·관리 안내만 갱신합니다. [평가 방법 및 결과](docs/S91_VALIDATION.md)

### 8-4 일반 대화와 승인 대기 비교

- 테스트 키 50문항의 업무 도구 선택은 48건에서 49건으로 늘었다. 평균 응답은 13.31초에서 13.33초로 집계됐다.
- 승인 대기 두 건과 별도 사용자의 일반 대화를 함께 실행했을 때 다른 사용자의 대기열 지연은 62.160초에서 0.005초로 감소했다. [비교 조건과 승인별 측정값](docs/S84_VALIDATION.md)

### 일반 대화 도구 승인 대기와 실행 재개

- Codex 초기 실행 대기 기본값을 330초로 조정했습니다. 승인 기한은 5분으로 유지합니다.
- 승인만 기다리는 도구 호출은 대화 순서를 유지하면서 다른 대화에 실행 자리를 양보합니다. 결정 후에는 자리를 다시 확보하고 요청의 소유자, 권한과 취소 상태를 확인합니다.
- 승인 대기와 실행 자리 재확보 시간을 따로 기록합니다. [동작 범위와 검증](docs/APPROVAL_SLOTS.md)

### 조건부 도구 노출과 스킬 작성 지원

[7-2C-3B·4 종합 검증](docs/C4_VALIDATION.md) · [50문항 대시보드](docs/C4_DASHBOARD.html) · [추가 13문항](docs/C4_SCENARIOS.csv)

- 일반 Codex 대화의 기본 일정·스킬 개발 도구는 필요할 때 검색하거나 추천으로 규격을 받습니다. 명시한 도구 노출과 권한을 유지하고 모바일 환경, 보안 입력, 다운로드, 준비된 카드에 맞춰 안내를 줄였습니다.
- 스킬 작성 템플릿과 개발 지침에 요청별 실행 예시, 오류·승인 처리, 카드 데이터 검증을 반영했습니다. 공통 도구 사용법의 길이와 형식을 점검합니다.

### 공통 도구 최적화 검증

[7-2C-3A 검증 기록](docs/C3A_VALIDATION.md) · [50문항 비교](docs/C3A_DASHBOARD.html) · [도구별 크기](docs/C3A_TOOLS.csv)

- 공통 도구 15개의 입력 제약과 전달 크기를 대조하고 기존 50문항과 같은 조건에서 도구 선택과 응답 시간을 비교했습니다.

## 2026-12-29 (KST)

### 일반 Codex 대화의 공통 도구 설명과 입력 규격 간소화

- 달력의 미사용 정의, 자동 생성 표시용 제목, 일괄 문서 편집의 중복 설명을 모델 전달본에서 제거했습니다. 비밀값 재승인과 JSON 안내를 함께 등록되는 도구 사이에서 한 번씩 제공하고, 완성 카드의 중복 출력을 막는 규칙은 유지했습니다.
- 도구 노출 정책과 서버 실행 검증은 그대로 유지합니다. 기존 대화의 내부 도구 목록 갱신과 대화 이력 복원, 권한별 안내 보존을 검사합니다.

### Plan 선택과 검토·종합 경로 개선

[7-2C-2A 검증 기록](docs/C2A_VALIDATION.md) · [50문항 대시보드](docs/C2A_DASHBOARD.html)

- 일반 대화와 명시적 Plan의 판단 지침을 복구하고, 한 결과를 위한 연속 조회와 별도 결과물 생성을 구분했습니다.
- 제한된 텍스트 분석에서 중간 검토를 마지막 검토와 합치고, 검토자가 채택한 단일 답변을 서버가 재확인해 그대로 표시할 수 있습니다. 변경이나 확인이 필요한 경우 기존 경로를 유지합니다.

### 일반 대화 지침 중복 제거와 도구 사용 순서 통합

[7-2C-1 측정 보고서](docs/C1_VALIDATION.md) · [R-9와 50문항 비교](docs/C1_DASHBOARD.html)

- 최신 일반 대화 구조에 7-2A·B를 재통합했습니다. 같은 요청에서 받은 도구 규격을 재사용하고 독립적인 기억 조회와 검색은 함께 요청하도록 안내합니다.
- 기억 조회·응답 형식·진행 보고 기본 문구를 실행 시점에 통합합니다. 사용자 편집과 코드 블록을 보존하고 해당 설명이 없는 환경에서는 기존 안내를 유지합니다. 키별 파일과 권한·승인 설정은 변경하지 않습니다.

### 진행 안내 뒤 Plan 인식과 가계부 저장 확인

- 일반 대화에서 진행 안내와 최종 답변을 구분하고 줄바꿈이 있는 Plan 헤더도 인식합니다. 작업 유효성 검사와 승인 절차는 유지합니다.
- 가계부 스킬 예시에 보고서 선택과 저장 검증 결과의 사용 조건을 명시했습니다. [검증 기록](docs/R8_VALIDATION.md)에 이전 추가 호출 원인과 동일한 10문항의 지침별 비교를 남겼습니다.

### 일반 대화 종합 검증

- PR #55와 R-6에서 같은 50문항을 교차 실행했습니다. [검증 기록](docs/R7_VALIDATION.md)과 [대시보드](docs/R7_DASHBOARD.html)에 첫 턴과 Plan 완료 기준의 도구 선택, 응답 시간, 호출 수와 토큰 사용량을 구분했습니다.
- 진행 안내 뒤에 여러 줄 Plan이 오면 계획을 인식하지 못하는 조건을 재현했습니다. 이번 검증에서 서버 동작은 변경하지 않았습니다.

### 업무별 지침 분리

- 연결한 스킬의 `references/tool-usage.md`를 도구 상세, 직접 호출 설명과 예약 후보에 제공합니다. 공통 지침은 일반 업무에 적용할 수 있도록 정리했습니다. [사용법과 검증 범위](docs/R6_SKILL_GUIDES.md)를 참고하세요.
- 웹과 Android Native의 기본 추천, 미리보기, 예약 도구명과 오류 안내를 정리했습니다. 개인이 저장한 추천과 지침은 유지합니다.

### 스킬별 설정과 기존 식별자 보존

- DB 버전 59에서 가계부 전용 열을 제거하고 기존 값을 소유자와 스킬 ID별 설정으로 이전합니다. 키 복제에도 같은 저장 구조를 적용합니다.
- 기존 패키지와 도구 ID, 버전, 일반 대화의 계정 연결을 유지합니다. 스킬 ID만 보고 가계부를 내장 스킬로 판정하던 규칙을 제거했습니다. [이전 검증 기록](docs/R5_SKILL_SETTINGS.md)을 참고하세요.

### 일반 대화 DB 정리

- DB 버전 58에서 서비스 전용 테이블과 열, 통합 뷰를 제거했습니다. 버전 전환 전에 DB와 키별 파일, 암호화 키를 백업해야 합니다. 서비스 전용 등록·상태·초안은 삭제됩니다.
- 이전 전용 대화와 메시지는 보관하고 진행 중이던 작업은 재실행하지 않습니다. 전용 예약은 취소합니다. 일반 대화는 기존 스킬과 모델 설정을 유지합니다.
- Plan과 진행 보고, 웹 및 Android Native의 진행 제목 표시에서 이전 전용 식별자 의존성을 정리했습니다. [변경과 검증 기록](docs/R4_STORAGE_AUDIT.md)을 참고하세요.

### 일반 대화로 통합

- 관리형·연결형 서비스 세션 등록, 위임, 실행, 마루이 앱 전달과 관련 웹·네이티브 설정을 제거했습니다. 일반 대화에서 키에 연결한 스킬을 사용합니다.
- 업그레이드 시 이전 전용 대화는 숨기고 관련 예약을 중지합니다. 실행 결과를 확인할 수 없는 작업은 자동으로 재전송하지 않습니다. 저장된 이력과 사용자 지침은 보존합니다.
- [R-3 검증 기록](docs/R3_GENERAL_ONLY.md)에 전환 범위와 테스트 결과를 기록했습니다.

### 일반 대화 공통 기능 분리

- 일반 대화의 Plan 단계, 응답 스트리밍, 기억 문서 편집, 주·보조 모델 설정과 스레드 복원 경로를 분리했습니다. DB 버전 57로 전환할 때 기존 대화의 단계 연결과 모델 설정을 보존합니다.
- 일반 도구의 실행 규격과 권한 검사를 공통 모듈로 옮겼습니다. 예약, 보관함, 파일과 외부 사실 조회에서 원래 대화와 소유자 범위를 확인합니다.
- 관리형 서비스와 외부 앱 연결은 기존 동작을 유지합니다. 서비스 전용 도구나 인증정보를 일반 대화에 자동으로 연결하지 않습니다.

### 일반 대화 도구 후보 추천

- 기존 분류 호출에서 등록명과 도구 설명을 보고 후보를 고릅니다. 추가 모델 호출은 만들지 않습니다.
- 주 모델이 직접 답하거나 추가 질문을 할 수 있고, 필요한 경우 전달받은 규격으로 도구를 호출하거나 기존 검색과 상세 조회를 사용합니다. 실행 시 권한, 승인, 입력 규격과 버전을 다시 확인합니다.

### 일반 대화 연결 사전 준비

- Codex 의도 분류에 쓸 빈 연결을 하나 준비하고, 새 대화에서도 키와 인증 상태가 일치하면 격리 및 계정 확인 후 새 임시 스레드를 시작합니다.
- 일반 대화의 이전 메시지와 알림·첨부 목록 조회 및 필요시 주 모델 연결 준비를 의도 분류와 병행합니다. 기존 권한, 승인과 도구 선택 절차는 유지합니다.
- 요청별 시간 기록에서 빈 연결 사용 여부, 주 모델 사전 준비 시간과 분류 후 남은 대기 시간을 확인할 수 있습니다.

### 일반 대화 사전 처리 시간 측정

- 기존 요청 지표에 분류 입력과 결과 처리, Codex 연결 및 스레드 준비, 첫 텍스트 조각 대기, 주 모델의 맥락·도구·지침 준비 시간을 추가했습니다.
- 새로 기록하는 필드는 소요 시간만 담습니다. 모델 선택, 스레드 재사용 조건, 분류 결과와 도구 실행 권한은 유지합니다.

### 도구 이름 검색과 중복 규격 생략

- 도구의 원래 이름과 소속 스킬 이름을 검색할 수 있습니다. 여러 기능이 필요하면 `also`로 한 번에 검색하고, 상위 후보에 실행 규격을 제공합니다. 같은 요청에서 이미 제공한 규격은 변경 여부를 확인한 뒤 요약합니다.
- 중복 검색에서도 현재 소유자·세션·채널의 사용 권한을 확인합니다. 선택한 도구의 전체 규격은 별도 조회할 수 있습니다.

### 도구 검색과 실행 규격 조회 통합

- 일반 대화와 관리형 서비스에서 `tool_search`의 `detail="execution"`으로 도구 후보와 실행 규격을 함께 받습니다. 별도 상세 조회가 필요한 항목은 생략 사유를 표시합니다.
- 기존 키의 공통 안내와 신규 키 템플릿에 상세 검색 절차를 반영합니다. 실행 시 채널과 권한, 버전, 입력값, 승인을 확인합니다.

### 스마트폰 예약 복구와 후속 질문 입력창

- 스마트폰 예약은 원래 대화가 만료되거나 삭제돼도 독립 실행합니다. 기존 등록 정보와 남은 회차를 이전합니다. 휴대폰에만 남은 예약은 예약 관리에서 일반 대화를 선택하고 확인한 뒤 다음 시각부터 재개할 수 있습니다.
- 의도 칩 아래 후속 질문 입력창은 키보드를 닫아도 높이와 전송 버튼을 유지합니다.

### 대화 화면과 첨부 파일

- 모바일 웹에서 본문이 자동으로 확대되지 않도록 채팅 글자 크기 설정을 유지합니다. 스크롤할 때 후속 질문과 복사 버튼이 고정된 요청 칩 뒤로 지나갑니다.
- Android에서 긴 답변을 지나 다음 칩까지 내렸다가 돌아오면 왼쪽 세로선이 사라지는 문제를 수정했습니다. 표 위 첫 문장이 잘리지 않도록 문단의 스크롤 위치를 초기화하고 윗여백을 보완했습니다.
- 대화 목록을 열거나 테마를 바꿔도 채팅 상단바와 상태표시줄에 같은 배경색을 적용합니다.
- 후속 질문 입력창은 한 줄로 얇게 표시합니다. 누르면 입력 공간이 커지고 전송 버튼이 나타납니다. 내용이 입력창 높이를 넘으면 오른쪽에 세로 스크롤바가 표시됩니다. 다른 곳으로 포커스를 옮겨도 작성하던 내용은 유지됩니다.
- 기존 대화의 의도 칩 화면에서는 연필을 눌러 새 주제 입력창을 엽니다. 새 대화만 축소 입력창으로 시작합니다. 후속 질문은 왼쪽 세로선과 ‘나’ 표시로 구분합니다.
- 칩 위 간격을 기존의 약 3분의 1로 줄이고 좌우 여백을 맞췄습니다. 대화 목록과 설정 영역의 배경색을 통일하고 추가·Plan·모델 버튼의 배경을 없앴습니다.
- 시각화·승인·보안 입력 카드를 투명한 배경과 테마 테두리로 표시합니다. 내려받는 HTML 카드 사본에만 밝거나 어두운 배경을 적용합니다.
- 요청 칩 편집창에 실시간 미리보기와 제목·키워드 글자 수, 편집 전 값으로 되돌리는 ‘원문 복원’을 추가했습니다.
- 자동 대화 제목 뒤에 불완전한 `"title` 표시가 남는 경우를 처리합니다. 기존에 저장된 이름은 변경하지 않습니다.

### 요청 칩 편집

- 칩 왼쪽에 키워드를 배치하고 오른쪽에 원문 복사, 다시 보내기, 편집 아이콘을 배치했습니다. 각 버튼에 테마 색상과 도움말을 적용했습니다.

- 개인 일반 대화의 요청 칩에서 ‘다시 보내기’ 오른쪽에 ‘편집’을 추가했습니다. 제목과 키워드 두 개까지 변경하거나 키워드를 모두 지울 수 있습니다.
- 변경 내용은 같은 키의 웹과 네이티브 앱에서 대화를 다시 열 때 반영됩니다. 원문과 답변, 작성 중인 후속 질문은 유지됩니다.

## 2026-12-28 (KST)

### 웹과 Android 채팅 테마

- 린넨 · 더스티 블루 · 세이지 등 12가지 조합을 라이트·다크로 제공합니다. 새 조합에서는 대화 목록과 상단 바, 내 말풍선, 전송 버튼에 다른 색을 사용합니다.
- 페이퍼 인디고와 퓨어 화이트의 직접 색상 선택을 유지합니다. 시스템 설정은 린넨 조합을 사용하며, 삭제된 테마의 저장값은 비슷한 새 테마로 옮깁니다.

### 시각화 카드 축소와 안쪽 여백

- HTML 시각화 카드는 설정한 너비를 유지하고 안쪽에 여백을 둡니다. 채팅창에서는 본문과 차트를 50%로 줄이고 입력칸과 버튼은 원래 크기로 유지합니다. ‘펼치기’를 누르면 원래 크기로 볼 수 있습니다.

### 웹 대화 목록과 채팅창 설정

- 대화 목록이 입력창과 연필 버튼을 덮도록 표시 순서를 바로잡았습니다. 목록을 닫으면 작성하던 초안이 유지됩니다.
- 설정 → 화면 → 채팅창에서 스타일 제목과 Original·의도 칩 선택 목록 사이의 큰 공백을 줄였습니다.

### 기존 서버의 일반 설정 조회 오류 수정

- 보조 모델 설정을 추가하기 전에 만든 DB에서 일반 설정을 열 때 HTTP 500이 발생하던 문제를 수정했습니다. Gateway가 시작할 때 빠진 열만 추가하며 기존 모델과 캐시 설정은 유지합니다.

### 요청 칩

- ‘수정해 다시 보내기’를 ‘다시 보내기’로 줄였습니다. 원문을 입력창에 불러온 뒤 전송을 누르면 새 요청으로 보냅니다.

### 시각화 카드와 첨부 파일

- 카드 상단의 파일명을 없애고 ‘펼치기’를 카드 바깥 오른쪽 위로 옮겼습니다. 긴 HTML도 설정한 너비와 글자 크기를 유지하며 내용 높이에 맞춰 표시합니다.
- 일시 바로 아래 ‘첨부 파일’을 누르면 클립 아이콘과 파일명이 촘촘한 세로 목록으로 열립니다. 각 파일명을 누르면 해당 원본을 내려받습니다.

### 보조 모델과 의도 칩 타임라인

- 일반 설정에서 보조 모델과 추론 강도를 주 모델과 별도로 지정하거나 ‘주 모델 따르기’로 되돌릴 수 있습니다.
- 의도 칩의 세로선을 왼쪽으로 옮겨 본문 폭을 넓혔습니다. 중간 메시지를 지운 뒤 마지막 후속 답변이 앞 주제에 묶여 있어도 세로선이 짧아지지 않습니다.

### Instant 대화 종료와 기존 기록 이전

- 고정 대화의 ID와 기록을 유지해 일반 대화로 전환합니다. 전용 모델, 맥락, 기록 삭제, AI 자율 발화 설정을 제거했습니다.
- 캘린더 사전 알림과 도구 관리 알림은 같은 키의 예약 실행 내역으로 전달합니다. 대화나 결과를 열 때 예약을 다시 실행하지 않습니다.
- 일반 대화의 도구 연결·Runner 설정은 기존 값을 따릅니다. 전용 계정 승인 조건은 수동 확인으로 전환합니다. 구버전 앱의 전용 API는 종료되므로 서버와 네이티브 앱을 함께 업데이트하세요.

### 스레드별 기억과 승인 범위

- 현재 요청에 시스템이 부여한 스레드 ID가 없으면 기존 대화 맥락을 따릅니다. 일반 대화의 AGENTS.md에 임시 ID 저장 금지, 일회성 요청의 일반화 금지, 스레드 간 명령·승인 재사용 금지를 한 항목으로 추가합니다. 기존 키에는 최초 적용 시 한 번만 병합합니다.

### 시각화 카드 맞춤 표시와 의도 칩 재시도

- 시각화 카드의 본문과 조작부를 나누고 표시 공간에 맞게 본문을 축소합니다. 기존 혼합형 HTML은 작은 상태에서 오작동하지 않도록 필요할 때 전체 화면에서 조작합니다.
- 의도 칩 대화 진입 시 축소 입력창을 표시합니다. 실패·중단된 질문을 해당 주제 안에 표시하며 재시도 내역을 같은 자리에 묶습니다. 이 기기에서 삭제 후 5초 안에 취소할 수 있습니다.

### 일반 대화의 기억 관리 지침 중복 제거

- 문서 도구에 포함된 검색·섹션 조회·수정 안내를 실행 지침에서 반복하지 않습니다. 사용자 문서와 저장·권한 규칙은 그대로 유지합니다.

### 의도 칩의 주제별 입력창

- 각 답변 아래 후속 질문 입력창을 두고 오른쪽 아래 연필에서 새 주제를 작성합니다. 뒤로 가기로 입력창을 닫아도 초안이 남습니다. 칩의 원문을 제목과 작업 버튼 사이에 배치하고 간격과 접힌 타임라인 길이를 줄였습니다.
- 기존 사전 판단과 대화 요청에 세션별 짧은 주제 번호를 전달합니다. 실행 지침은 현재 주제를 우선하되 같은 세션의 맥락을 공유하도록 안내합니다. 식별자 전용 모델 호출은 없으며 Original의 전송 순서와 입력 방식을 유지합니다.

### 시각화 카드 크기와 전체 화면

- 채팅 중 미리보기의 가로·세로를 화면의 짧은 변까지로 제한합니다. 긴 내용은 카드 안에서 스크롤하고 ‘펼치기’로 전체 화면에서 봅니다. 기존 입력을 유지하며 승인과 보안 입력 양식은 별도로 처리합니다.

### 질문 칩 고정과 원문 편집

- 질문 원문을 칩 안에 표시하고 원문을 접어도 복사·수정 버튼이 보이게 했습니다. 키워드는 두 개까지 표시합니다. 상태와 펼침 표시를 벡터 아이콘으로 바꾸고 그림자와 세로 여백, 실행 중인 항목 간격을 줄였습니다.
- 답변이 짧을 때도 마지막 질문을 화면 상단에 배치합니다. 답변이 길어질 때도 자동 스크롤 후 칩 위치를 유지합니다.
- 웹에서 AI가 작성 중인 본문과 표에도 채팅창의 카드 글자 크기를 적용해 완료 시점에 글자 크기가 바뀌는 문제를 수정했습니다.

### 선택형 의도 칩 타임라인

- 설정 → 화면 → 채팅창에서 Original과 의도 칩을 선택합니다. 테마에 맞춘 제목과 키워드, 상단 고정, 질문·답변 독립 접기, 후속 질문 묶기를 지원합니다. 일반·Instant의 기존 사전 판단 결과를 재사용하며 과거 대화는 다시 처리하지 않습니다.
- 질문 원문과 대화 순서를 유지합니다. 승인과 보안 입력은 기존 카드에서 확인하며, 답변을 접을 때 따로 제출하거나 다시 실행하지 않습니다.

### 시각화 카드와 보안 입력 준비 표시

- 웹과 Android 네이티브 앱에서 카드 준비 문구를 테마 기반 오로라와 테두리 빛이 있는 영역에 표시합니다. HTML과 보안 입력 폼을 처음 불러오는 동안에도 적용합니다. 기존 대화를 다시 열 때도 실제 로딩 중에는 잠시 표시될 수 있습니다.
- Gateway가 기존 preview 이벤트에 보안 입력 여부만 추가합니다. 입력 폼은 기존 controls 응답을 검증한 뒤 표시합니다. 일반·Instant 실행 안내와 tool_secure_input 설명에 준비 표시의 주체와 의미를 명시했습니다. 사용자별 지침, 승인 및 전달 규칙은 유지합니다.
- Chromium에서 모의 응답으로 320·740·1100px 너비와 테마 변경, 동작 줄이기, HTML 및 보안 입력 전환을 확인했습니다. Gateway 테스트 28건, Android Robolectric 테스트 40건과 디버그 빌드 및 린트를 통과했습니다. Android 실기기와 운영 배포는 검증하지 않았습니다.

### 일반·Instant 기억 조회 방식 선택

- 모델이 요청과 목차를 보고 필요한 섹션을 바로 읽거나 검색합니다. 서로 독립적인 섹션은 한 번에 병렬로 요청합니다.
- 기존 키에서 이전 서버 기본 문구를 한 번 교체하고 개인 지침을 보존합니다. 신규 키의 기본·사용자 지정·빈 지침 발급에도 같은 조회 규칙을 적용합니다.
- 관련 테스트 95개가 통과했습니다. 일반·Instant 모의 대화에서 세 섹션의 병렬 요청과 제목이 없는 문서의 검색 경로를 확인했습니다. 기존 키 두 개의 지침 사본에서 실행 안내와 재시작·토큰 교체 후 중복 여부를 검증했습니다. 실제 모델의 선택은 요청과 각 키의 문서 구성에 따라 달라집니다.

### 스마트폰과 Gateway 예약의 반복 설정 통합

- Android 일반 대화와 예약 관리에서 문자·앱 알림 검토에 간격 반복(60분 등), 요일, 월말, 종료 시각과 횟수를 지정할 수 있습니다. 휴대폰에서 확인한 뒤 저장하세요.
- Gateway가 다음 회차를 계산하고 해당 기기가 실행합니다. 기존 한 번·매일 예약은 그대로 유지되며 수정 후 저장하면 공통 규칙을 사용합니다. 웹과 다른 기기에서는 스마트폰 예약을 열 수 없습니다.

### 일반·Instant 기억문서 섹션 조회와 편집

- 사전 판단에서 선택한 공유 기억문서의 목차를 응답 모델에 함께 전달합니다. 문서당 첫 40개 제목은 목차 조회 없이 섹션 ID와 리비전으로 바로 읽을 수 있습니다.
- 공유 주제 문서와 기존 `MEMORY.md`의 Markdown 제목으로 목차를 만들고, 선택한 섹션을 리비전과 함께 읽습니다. 긴 섹션은 경계 안에서 이어 읽고 문서가 바뀌면 목차를 다시 확인합니다. 제목 없는 문서는 기존 방식으로 열 수 있습니다.
- 대화에서 여러 주제를 저장할 때 제목을 사용하고 수정할 때 관련 섹션을 편집하도록 도구와 지침을 갱신했습니다. 전체 교체에는 전체 읽기가 필요하며, 대화에서 부분 수정할 때는 읽은 섹션의 정확한 문구를 사용합니다.
- 일반·Instant 모의 Codex 대화에서 사전 선택 후 `read_section`과 `update`만 호출해 저장하는 흐름을 확인했습니다. 목차 이어 보기와 리비전 충돌을 포함한 관련 테스트 36개가 통과했습니다. 도구 검증에서 섹션 경계, 문서 변경 충돌, 서비스 범위 제한과 기존 문서 호환을 확인했습니다.
- 운영 배포 후보에서 관련 테스트 90개와 Antigravity 세션 연동을 확인했습니다. 개발 작업본의 첨부 이력 URL 테스트 실패는 변경 전 커밋에서도 재현했습니다. 운영 Gateway 재배포는 자동 승인 검토에서 차단됐습니다.

### 캘린더 주말 색상

- 웹과 Android 네이티브 앱의 월간 캘린더에서 토요일 요일과 날짜는 파란색, 일요일 요일과 날짜는 빨간색으로 표시합니다. 날짜를 선택한 뒤에도 주말 색상이 유지됩니다.

### 스마트폰 예약 카드와 실행 결과

- Android에서 대화로 등록한 스마트폰 예약을 답변 아래에서 관리하고, 같은 기기의 원래 대화에서 실행 결과를 확인할 수 있습니다. 구버전에서 저장한 결과는 해당 대화와 기기의 예약 ID를 확인할 수 있을 때만 복원합니다.

### 일반 대화에서 스마트폰 분석 예약

- Android에서 이 기기의 앱 알림과 문자를 한 번 또는 매일 검토하도록 요청할 수 있습니다. 휴대폰에서 확인 후 등록하며 설정의 예약 관리에서 수정·취소할 수 있습니다. 실행 결과는 원래 대화 또는 예약 실행 내역에서 확인하세요.


- Android 홈 화면 위젯의 연필 버튼에서 글자 크기를 위젯별로 조절하고 미리 볼 수 있습니다.

### Android v1.1.0 · 스마트폰 앱알림 및 문자 데이터 수집 기능 개발

- 앱 알림 수집 필터의 위아래 간격을 맞췄습니다. 이번 배포부터 1.1.0을 기준으로 패치 버전을 자동으로 올립니다.

### 스마트폰 데이터 설정과 Android 홈 화면 위젯

- 스마트폰 데이터 설정 8개 화면에 테마별 카드와 고정 버튼을 적용했습니다. 통합 조회, 앱별 수집 스위치, 보관 기간 선택, 입력 조건별 필터와 삭제 확인을 추가했습니다.
- 네 가지 위젯에서 직접 설정한 요청을 새 대화 입력창에 채울 수 있습니다. 위젯의 연필 버튼에서 요청과 레이아웃을 수정합니다. 전송은 앱에서 직접 합니다.

## 2026-12-27 (KST)

### Android 예약 관리 통합과 채팅방 뒤로가기

- 예약 관리에서 Gateway와 이 스마트폰의 예약을 함께 보고 실행 위치별로 필터링할 수 있습니다. 스마트폰 도구는 일반 대화의 도구 직접 실행 설정에서 선택합니다. 기존 예약과 남아 있는 마지막 결과는 유지하며 이후 결과는 예약 실행 내역에 회차별로 표시합니다.
- 채팅방에서 뒤로가기를 누르면 새 채팅으로 이동합니다. 새 채팅에서 다시 누르면 앱 화면이 닫힙니다. 키보드나 메뉴가 열려 있으면 먼저 닫힙니다.

### 일반 대화에서 스마트폰 도구 직접 사용

- 네이티브 일반 대화에서 알림·문자를 직접 요청할 수 있습니다. 도구 제안 토글과 질문별 사전 분류를 제거했습니다. 내용 분석은 필요할 때만 임시로 처리하고 원문은 해당 기기에서 엽니다. 공유 대화와 Instant에는 제공하지 않습니다.

### 네이티브 스마트폰 데이터

- 문자 수집에서 현재 설정을 저장한 뒤 과거 문자를 가져옵니다. 한국 대표번호 표기 차이를 처리하고 수신·발신 및 SMS·MMS별로 선택한 문자함만 조회합니다. 결과 화면에서 제외 사유별 건수와 기존 기록을 확인할 수 있습니다.

- 앱 알림과 문자 복사본을 단말에 암호화해 보관하고 허용한 범위에서 AI 조회와 일일 검토를 실행하는 개발 버전을 추가했습니다. 일반·Instant 대화에서 `/mobile`로 시작합니다. 실기기 검증과 외부 서비스 연동은 남아 있습니다.

### 예약 실행 내역·캘린더·테마·앱 아이콘 UI 개선

- **예약 실행 내역**: `모두 읽음`과 `전체 삭제`를 우측 상단 헤더로 옮기고 선택 토글을 제거했습니다. 각 실행 건을 세로 여백이 있는 개별 둥근 카드로 분리했으며, 카드를 오른쪽에서 왼쪽으로 스와이프하면 빨간색으로 변하면서 일정 거리 이상 넘길 때 바로 삭제됩니다.
- **캘린더 및 일정 수정**: 상단 여백을 줄이고 기존 인라인 토글 대신 `+` 버튼 왼쪽의 표시 항목 아이콘 버튼으로 둥근 체크박스 다이얼로그를 열어 `개인 일정`·`도구 예약` 표시를 선택하게 변경했습니다. 날짜별 일정 영역은 필터 탭(`전체`·`개인 일정`·`도구 예약`)과 좌측 포인트 바 카드(개인 일정 수정·삭제, 도구 예약 일시정지·수정·삭제·지금 실행 및 펼침 상세)로 개편했고, `개인 일정 수정` 화면도 둥근 입력칸·달력 아이콘·하단 Pill 버튼으로 정리했습니다.
- **대화창 모델명 생략 및 레이아웃 정돈**: 일반 AI 응답 상단에 반복 표시되던 `Codex` 등 모델/백엔드 이름 라벨을 대화창 본문에서 숨겼습니다(예약 실행·도구 실행·컨텍스트 이벤트 라벨은 유지). `작업 · 완료` 요약과 `작업 내역` 버튼 사이 세로 여백을 줄이고, AI 응답 하단의 날짜와 복사 버튼을 왼쪽 끝으로 이동했습니다.
- **대화 목록 고정 핀 아이콘 제거**: 대화 목록에서 고정된 대화 제목 앞에 붙던 `📌` 핀 아이콘을 제거했습니다.
- **퓨어 화이트 포인트 색 직접 선택**: Android와 웹에서 `퓨어 화이트` 테마 선택 시 추천 포인트 색 8종 및 직접 색상 선택(RGB 슬라이더·HEX 입력/웹 컬러 피커)으로 포인트 색을 지정할 수 있습니다.
- **앱 아이콘 4종 추가**: 기존 아이보리·세이지·블랙에 밝은 톤 4종(화이트·스카이·피치·라벤더)을 추가해 총 7종을 3열 그리드에서 선택할 수 있습니다.

### 웹과 Android 예약 카드

- 채팅과 설정의 예약 관리 목록에서 제목 오른쪽에 다음 실행까지 남은 시간이 표시됩니다. 반복 예약은 가장 가까운 회차를 기준으로 합니다. 시간 줄을 눌러 상세 내용을 펼치면 예약 ID를 복사하거나 실행 결과 알림을 바꿀 수 있습니다.
- 일시정지·재개, 수정, 삭제, 지금 실행을 카드 하단에 배치했습니다. 알림 변경은 예약 시각과 남은 횟수를 유지합니다.

### 기억 문서 검색어 입력 검증

- `markdown_document`의 `search`에는 비어 있지 않은 검색어가 필요합니다. 도구 스키마와 실행 안내에 이를 명시하고, 빈 검색어 오류에는 수정할 항목을 표시합니다. `list`, `read`, `read_many`는 검색어 없이 사용할 수 있습니다.

### 기억과 도구를 함께 찾는 요청의 검색 순서

- 모델이 정확한 도구명을 알고 있고 두 검색이 독립적이면 도구 검색과 기억 발췌 검색을 같은 묶음에서 진행합니다. 기억을 봐야 도구를 알 수 있으면 기억을 먼저 검색하고 확인한 도구명으로 검색합니다. Gateway는 모델이 요청한 검색과 기존 권한 검사를 처리합니다.
- 컴퓨터방 조명 모의 비교에서 필요한 값이 한 발췌에 들어 있는 조건으로 변경 전후를 각각 두 번 실행했습니다. 검색은 3회에서 2회로 줄었고 평균 응답은 20.65초에서 16.23초로 줄었습니다. 캐시된 입력을 포함한 총 토큰은 비슷했습니다. 도구명이 주어진 경우 두 검색을 같은 묶음에서 시작하는 것도 확인했습니다.

### 일반 대화와 Instant에서 장기기억 검색 우선 적용

- 사전 판단에서 고른 기억 문서의 경로를 응답 모델에 전달합니다. 모델은 해당 문서의 최대 240자 발췌를 먼저 확인하고 정보가 부족하거나 원문이 필요할 때 본문을 읽습니다. 기존 키의 개인 지침을 보존하면서 공통 검색 지침을 한 번 추가합니다.
- 마루이방 조명 회귀 테스트에서 검색 발췌만으로 저장된 ID를 제어 인자에 사용했습니다. 첫 발췌에 ID가 없을 때만 본문을 읽는 경우도 검증했습니다. 기기 제어는 모의로 재현했습니다.
- 운영 문서 사본을 격리 환경에서 검증했습니다. 일반 대화와 Instant 모두 최초 문맥에는 경로만 들어갔고 검색 결과 240자에 저장된 ID가 포함됐습니다. 운영 배포는 보류합니다.

### 개발 폴더와 운영 배포 체크아웃 분리

- GitHub Actions와 운영 배포 스크립트가 `~/Desktop/LLMServer-production`을 사용하도록 바꿨습니다. 개발은 `~/Desktop/LLMServer`에서 계속할 수 있습니다.
- 운영 체크아웃으로 첫 Gateway 배포를 완료했습니다. 기존 Docker 볼륨을 연결한 상태에서 웹 채팅과 Codex 응답을 확인했습니다.

## 2026-12-26 (KST)

### 이미지가 포함된 긴 Codex 대화 재개 복구

- Codex 대화를 다시 열거나 분기할 때 스레드 메타데이터만 받아오도록 변경했습니다. 이미지가 포함된 전체 기록이 RPC 크기 한도를 넘어 연결이 끊기던 문제를 해결했으며, 기존 대화 기록은 그대로 사용합니다.

### GitHub Actions APK 배포 버전 자동 증가

- 게시용 APK의 `versionCode`와 숫자형 `versionName`의 마지막 값을 운영 Gateway의 배포 버전에서 각각 1 올립니다. 첫 게시와 검증 전용 빌드는 Gradle 기본 버전을 사용합니다.
- APK에 실제로 들어간 버전과 서명을 검증하고, Gateway 게시와 다운로드 검증을 통과한 버전으로 GitHub Release를 생성합니다.

### Mac GitHub Actions 빌드와 배포 수정

- Docker Desktop 빌드에서 macOS 로그인 키체인 의존성을 제거했습니다. Gateway와 Android는 병합된 커밋을 빌드하며, 수동 실행에 별도 빌드·서명 검증 모드를 추가했습니다.
- 기존 Android 빌더와 릴리스 키를 사용합니다. 운영 APK보다 낮거나 같은 버전의 게시를 차단하고, 기존 업데이트 정책을 유지하며 실제 APK 다운로드의 크기와 SHA-256을 확인합니다.
- 네이티브 단위 테스트의 설정 화면 항목 수를 현재 화면에 맞췄습니다.

### 키 표시 이름 및 친구 1:1 공유 대화 · 실험실 설정 (`friend` 브랜치)

- **관리자 키 표시 이름**: Gateway 키 생성 및 수정 화면(`/keys`)에 사용자 표시 이름(`display_name`) 입력 필드를 추가했습니다. 보호된 운영자 키도 표시 이름을 설정할 수 있습니다.
- **친구 검색·요청 및 1:1 공유 대화 자동 생성**: 사용자 이름으로 다른 Gateway 키 사용자를 검색해 친구 요청을 보내고 수락·거절할 수 있습니다(`GET /v1/friends/search`, `GET /v1/friends`, `POST /v1/friends/requests`, `POST /v1/friends/requests/{id}/accept|reject`, `DELETE /v1/friends/{id}`). 요청을 수락하면 친구 요청자(마스터)의 일반 AI 세션을 사용하는 1:1 공유 대화가 자동으로 생성됩니다.
- **`@ai` 멘션 호출·실시간 동기화·직접 초기화**: 공유 대화에서는 내 메시지와 상대방 메시지(상대방 이름 표시)가 구분되어 실시간 SSE(`GET /v1/friends/sessions/{id}/stream`)로 동기화되며, `@ai` 멘션이 포함된 메시지를 보낼 때만 마스터의 기존 일반 세션 권한으로 AI가 응답합니다(승인 권한은 마스터 전용). 공유 대화창에서 대화 기록과 AI 문맥을 직접 초기화(`POST /v1/friends/sessions/{id}/reset`)할 수 있습니다.
- **공유 대화 Silent 모드 전환 및 대화창 상단 제목 제거**: 친구 공유 대화에서 기본 상태를 AI 응답으로 전환하고, **Silent** 버튼을 `Plan` 버튼 왼쪽에 배치했습니다. Silent 모드를 켜면 AI가 응답하지 않고(`silent: true`) 사람 간 메시지만 저장되며 `Plan` 버튼도 일시적으로 숨겨집니다. 또한 웹과 `MaruiAndroidNative` 대화창 상단 고양이 아이콘 오른쪽의 대화 제목을 제거해 배지가 깔끔하게 표시되도록 정리했습니다.
- **관리자 로그인 화면 가운데 정렬**: `/keys` 관리자 로그인 화면의 상단 제목·안내 문구(`.page-head`)와 하단 저작권 푸터(`.settings-credits`)가 가운데 정렬되도록 `key_web/style.css`로 스타일을 옮겨 CSP(`style-src 'self'`) 환경에서도 정상 적용되게 수정했습니다.
- **웹 AI 일반 답변 카드 박스 제거**: `#messages :where(.answer-card, ...)` 규칙의 높은 선택자 우선순위 때문에 일반 AI 텍스트 답변까지 카드 테두리·배경에 감싸이던 문제를 수정해, Android 네이티브 앱과 동일하게 일반 AI 답변은 카드 없이 표시되고 시각화·미리보기·일정·승인 등 카드가 필요한 응답만 카드로 표시되도록 맞췄습니다.
- **사진 썸네일(`?thumb=true`) 및 웹·Android 하이브리드 캐시**: 서버에 `Pillow` 기반 480px 썸네일 생성과 SQLite `image_thumbs` 캐시를 추가해(`/images`, `/uploads`, `/artifacts`) 채팅 목록에서는 경량 썸네일만 수신하도록 개선했습니다. 웹은 `Cache-Control: private, no-store`를 유지하면서 탭 내 메모리 LRU 캐시(48건, 로그아웃 시 즉시 해제)로 중복 다운로드를 제거했고, `MaruiAndroidNative`는 `X-Marui-Client: android-native` 요청에 대해 8시간 `max-age=28800` + `ETag`(`304`)와 앱 내부 2단 캐시(메모리 `LruCache` + 8시간 TTL 자동 삭제 디스크 캐시)를 적용했습니다.
- **웹 모델 및 추론 수준 선택 시트 Android 동일화**: 웹 대화창의 **모델 및 추론 수준** 팝업(`#model-dialog`)을 Android 네이티브 앱과 동일하게 상단 닫기(`×`) 버튼·가로 스크롤 모델/추론 강도 필(Pill) 선택·하단 전체 너비 기본 색상 `적용하기` 버튼 구조로 통일했습니다.
- **실험실 설정 토글 및 Android 네이티브 연동**: 채팅 웹과 `MaruiAndroidNative`의 **설정 → 친구 및 실험실**에 **친구 관리**와 **실험실** 화면을 추가했습니다. 실험실의 `AI 응답 시 직전 사람 간 대화(Silent) 맥락 함께 전달` 토글(`GET/PUT /v1/settings/lab`)로 맥락 포함 모드와 단건 전달 모드를 모두 테스트할 수 있습니다.

## 2026-12-25 (KST)

### Ubuntu Runner 재부팅 자동 복구 및 키 삭제 시 러너 제거

- 호스트·Docker VM 재부팅 후 `prepare-disk.sh`가 크기가 변하지 않은 정상 ext4 이미지에도 `resize2fs`를 무조건 실행해 `e2fsck -f` 오류로 기동이 막히던 문제를 수정했습니다. 재부팅 시에는 `e2fsck -p`로 저널 복구만 수행하고, 실제 디스크 증설이나 중단된 증설 복구가 필요할 때만 `e2fsck -f -p` 후 `resize2fs`를 실행합니다.
- 재부팅 후 `losetup`이 새 loop 번호를 할당해 중지된 러너 컨테이너의 기존 `local.marui.root-volume` 라벨과 달라진 경우, `runner-controller`가 기존 중지 컨테이너와 구 loop 볼륨을 정리하고 새 loop 볼륨으로 자동 재바인딩해 Ubuntu Runner를 기동하도록 수정했습니다.
- Gateway 키를 삭제하면 `runner-controller`가 해당 키에 연결된 Ubuntu Runner 컨테이너를 중지·제거하고 관련 loop 장치·볼륨·네트워크·`marui-deps-<scope>:*` 이미지·SSH 키 디렉터리까지 함께 정리하도록 변경했습니다. 키가 남아 있는 상태에서 Ubuntu Runner만 끈 경우에는 기존처럼 컨테이너만 중지하고 디스크를 보존합니다.
- `ops/retain_images.py`가 Docker Desktop containerd 이미지 스토어의 매니페스트 리스트 ID를 인식하도록 보완하고, 배포 검증 후 직전 버전 이미지 정리(`--keep 1`)와 dangling 이미지·BuildKit 캐시 정리(`--prune-cache 8GB`)를 한 번에 수행할 수 있게 확장해 배포 절차(`AGENTS.md`)에 반영했습니다.

### Android 네이티브 앱 자체 강제 업데이트 배포

- 플레이스토어 없이 `MaruiAndroidNative` APK를 자체 서버 볼륨(`/state/gateway/android-releases`)에서 배포할 수 있도록 공개 API(`GET /v1/android/update`, `GET /v1/android/update/apk`)와 메타데이터 로더(`app/android_updates.py`)를 추가했습니다. 로그인 전·후 모두 조회 및 다운로드할 수 있습니다.
- 빌드한 APK의 SHA-256 해시와 `release.json`을 원자적으로 생성해 서버 볼륨 또는 실행 중인 `gateway` 컨테이너에 복사 등록하는 CLI 스크립트(`scripts/publish_android_apk.py`, 기본 강제 업데이트)를 추가했습니다.
- `MaruiAndroidNative` 앱이 접속 시 최신 버전을 자동 확인(설정 최하단 버전 탭 시 수동 확인)하고, 구버전이면 강제 업데이트 팝업을 표시해 진행률과 함께 APK를 내려받고 SHA-256 검증 후 Android 패키지 설치기를 실행하도록 구현했습니다.

### 키별 도구 패키지 이미지 보관

- Runner Controller가 키마다 가장 최근에 만든 `marui-deps-*` 이미지를 유지합니다. 준비 중이거나 컨테이너가 참조하는 이미지는 보호하며, 이전 패키지 환경이 정리됐으면 다시 설치할 때 승인을 요청합니다.
- 기존 대화에도 전달하는 도구 설명과 실행 지침, 개발 에이전트 안내, 기본 지침 및 사용자 가이드를 갱신했습니다.

## 2026-12-24 (KST)

### v1.0.0 · Multi-Hue 11종 테마와 전체 UI/UX 개편

- **v1.0.0 버전 관리 및 저작권·개발자 정보 반영**: 앱(`versionName "1.0.0"`, `versionCode 52`)과 웹·서버 버전을 `v1.0.0`으로 공식 관리하며, 설정 최하단 로그아웃 버튼과 같은 줄 오른쪽에 회색 `v1.0.0`을, 가장 아래에 `© 2026 마루랑 루이. All rights reserved.` 및 `Developed by 송영준 (Yeongjun Song)`을 표시합니다. 웹 메타태그·안내·키 관리·업데이트 페이지와 `pyproject.toml`에도 개발자 및 저작권 정보를 반영했습니다.
- **신규 앱·웹 아이콘 및 알림 아이콘 적용**: 웹 파비콘·터치 아이콘·PWA 매니페스트 아이콘을 `app-ivory.png`로 교체했고, Android 앱은 **설정 → 화면 및 테마 → 앱 아이콘**에서 **아이보리**·**세이지**·**블랙** 3종 아이콘을 선택해 전환할 수 있습니다. Android 상단 알림 아이콘(`ic_message`)은 기기의 라이트·다크 테마에 맞춰 `logo-dark`/`logo-light`로 자동 전환됩니다. 웹 대화 목록 레이아웃도 Android 앱과 동일하게(플랫 목록·활성 강조 카드·단일 하단 바) 통일했습니다.
- 웹(`/conversions`, `/keys`, `/guides`, `/updates`, `/offline`)과 Android 네이티브(`MaruiAndroidNative`)의 기존 26종 테마를 `themes.json` 단일 기준의 Multi-Hue 11종(라이트 7종 · 다크 4종, 순백 화이트 바탕의 **퓨어 화이트(`pure-white`)** 포함)과 14개 시맨틱 컬러 토큰으로 전면 교체했습니다. 시스템 설정은 라이트에서 `botanical-terracotta`, 다크에서 `midnight-amber`를 적용하고 기존 테마 ID는 자동 이관합니다.
- **전체 UI/UX 및 아이콘 재구성**: 프로토타입 기준의 Multi-Hue 고양이 마스코트(28px 상단 바 · 72px 홈 카드), 상단 상태 배지(`온라인`/`Instant`), 비대칭 사용자 말풍선(`16 16 4 16`), 둥근 입력창·Pill 버튼(`+`, `✦ Plan`, 2줄 세로 배치 `모델명 / 추론 수준 ▾`)·원형 전송 버튼, 모델 및 추론 수준 **Bottom Sheet**와 가로 Pill 선택, `bgBase` 바탕 위 그룹화된 `bgSurface` 카드 리스트(`16px` 모서리, 바깥 섹션 라벨, `›` 셰브론), 둥근 모서리(`20px`/`20dp`)와 하단 버튼 여백이 확보된 팝업 다이얼로그, 캘린더·Ubuntu Runner·Tool Runner·알림·스킬·Gateway SDK·예약 결과함·Gateway 키 관리 카드 레이아웃을 웹과 Android 네이티브에 함께 반영했습니다.
- **대화창·목록·설정 화면 세부 다듬기**:
  - 대화창의 `✓ 작업 · 완료 (시간)` 요약, `작업 내역 N건 ›` 버튼과 펼쳤을 때의 작업 내역 본문 목록, `Markdown 문서를 저장했습니다.` 같은 도구 알림 문구의 상자·테두리를 모두 제거했습니다. 작업 내역 제목은 `primary` 글자색으로 구분하고, 도구 알림은 본문보다 작고 연한 글씨(`textMuted`)로 표시합니다.
  - `✦ Plan` 버튼에서 `ON/OFF` 문구를 빼고 모델명과 추론 수준을 2줄로 세로 배치했습니다. AI 일반 답변은 카드에 감싸지 않고 대화창 전체 가로 폭을 사용하며, 시각화 카드·비밀값 카드·사진·비디오/실시간 스트리밍은 둥근 모서리(`16px`/`16dp`) 카드로 감쌉니다. 비밀값 카드는 장황한 안내 문장을 빼고 입력 항목과 버튼 위주로 간소화했습니다.
  - 응답 처리 중 대기열(큐)에 쌓이는 사용자 요청을 테마에 맞는 둥근 카드, `대기 N` 배지, `즉시 보내기` Pill 버튼으로 정리했습니다.
  - 상단 고양이 아이콘 탭 동작을 제거했고, 대화 목록의 별도 `현재 대화` 섹션을 없애고 현재 열어둔 대화가 `일반 세션` 최상단에 음영·`열림` 배지로 표시되도록 변경했습니다.
  - 설정의 `일반 & Instant 대화 세션` 메뉴를 `대화 세션`으로 변경하고 Instant 컨텍스트 유지 시간·크기 설정과 일반 설정 내 Instant 기본 모델 설정을 제거했습니다. `대화 지침 및 장기기억` 메뉴를 `기억문서`로 바꾸고 폴더별 문서는 기본 접힘 상태로 시작합니다.
  - 설정 로그아웃 버튼을 하단 고정에서 해제해 설정 창 최하단 스크롤 끝의 왼쪽 정렬 빨간 텍스트 버튼으로 이동하고, 같은 줄 오른쪽에 `v1.0.0` 버전을, 그 아래에 저작권·개발자 정보를 배치했습니다.
  - Android `이 기기에서 앱 알림 설정` 화면의 `이 기기에서 앱 알림 받기` 토글이 실제 알림 수신 상태(`message_delivery`)를 읽도록 수정해 활성화 상태가 정상 반영되게 했습니다.
  - Gateway SDK 네임스페이스 필터 버튼(`전체`, `ai` 등) 위아래 여백을 확보했고, 캘린더의 `개인 일정`·`도구 예약` 필터는 테두리 없이 각 라벨과 토글을 가까이 묶고 두 항목 사이 간격을 넓혀 구분하기 쉽게 다듬었습니다.
- **홈 화면 자주 쓰는 요청 편집·대화 목록·자동 재개·키 복제 CLI 추가**:
  - `+ 새 대화 시작` 버튼의 배경 채움을 빼고 현재 테마 기본 색(`primary`) 테두리와 텍스트만 표시하도록 변경했습니다.
  - 신규 키 첫 로그인과 부트스트랩(첫 설정 카드)이 Instant가 아닌 일반 대화 채널에서 진행되도록 정리하고, 기억문서 설정 진입 시 불필요한 Instant 세션 호출을 제거했습니다.
  - 초기 대화창의 즐겨찾기 명령어(자주 쓰는 요청) 3개를 사용자가 직접 편집할 수 있게 했습니다. 항목이 채워져 있을 때는 옆 `×` 버튼을 표시하지 않고, 버튼을 길게 누르면(웹은 길게 누르기·우클릭) 버튼 바로 위에 **수정·삭제** 아이콘 툴바가 표시됩니다. 비어 있는 슬롯도 오른쪽 `+` 없이 `＋ 자주 쓰는 요청 추가` 버튼만 깔끔하게 표시하며, 초기 대화화면에서 키보드를 올리면 즐겨찾기 버튼이 찌그러지지 않도록 자동으로 숨겨집니다.
  - 앱과 웹의 모든 팝업 다이얼로그를 둥근 모서리(`20dp`/`20px`) 카드로 통일하고 하단 액션 버튼 아래 여백을 확보했습니다.
  - 대화 목록 배경을 채팅창과 동일한 `bgBase`로 맞추고, 세션 메뉴(`...`) 버튼이 열릴 때 흰색 배경으로 바뀌지 않고 투명하게 유지되도록 수정했습니다.
  - 대화 삭제, 설정 진입 후 닫기(`×`) 또는 뒤로 가기 시 대화 목록 창이 닫히지 않고 그대로 유지되도록 개선했습니다.
  - 종료·만료된 대화 세션에서 별도의 재개 버튼을 없애고, 사용자가 평소처럼 메시지를 입력해 전송하면 자동으로 세션을 재개한 뒤 요청을 처리하도록 변경했습니다.
  - 대화 입력창 `+` 버튼 메뉴를 아이콘 두 개 가로 배치에서 `사진 첨부`·`파일 첨부` 아이콘+라벨 세로 메뉴로 변경했습니다.
  - 기존 키의 권한·기억문서·스킬·도구 라이브러리(도구 ID·승인 스탬프 재매핑)·비밀값 보관함(새 키 소유자로 재암호화 및 활성 링크 스탬프 재계산)을 모두 복제하면서 초기 `BOOTSTRAP.md`만 넣어 새 키를 생성하는 CLI 스크립트(`server/scripts/clone_key.py`)를 추가했습니다.
- 웹과 Android 네이티브의 모든 체크박스를 토글 스위치로 통일했고, 상단 바의 `개선 요구!!` 말풍선을 **설정 → 지원 및 피드백 → 개선 요구사항**(및 고양이 아이콘 길게 누르기)으로 옮겼으며, 대화 목록의 중복 로그아웃 버튼을 제거하고 설정 허브로 일원화했습니다.
- 가로 스크롤 단일 줄 Pill 탭, 실시간 글자 크기 미리보기 카드, 알림 설정 즉시 자동 저장 및 AI 자율 발화 꺼짐 딥링크, Gateway SDK 검색 및 네임스페이스 필터, `Secondary` 색 계층(Plan 토글·작업 내역·안내 카드·캘린더 도구 일정·러너 연결 상태)을 웹과 Android 네이티브에 함께 반영했습니다.

### 일반 대화와 Instant 기본 지침 간소화

- 영준 키의 공통 문서 9개를 상황, 실행 조건, 결과 확인, 실패 대응이 드러나도록 정리했습니다. 개인 지침과 기억, 세션 지침은 보존합니다.
- 신규 키의 기본·사용자 지정·빈 지침 발급은 하나의 핵심 지침과 같은 상세 문서 8개를 사용합니다. 사용자가 입력한 문구를 보존하고 상세 절차의 반복 저장을 줄였습니다.

### 새 기억 저장 언어

- 웹과 Android 네이티브에서 키별 새 기억 저장 언어를 영어(기본값) 또는 대화 언어로 선택할 수 있습니다.
- 일반 대화와 Instant에 현재 값을 전달합니다. 새 장기기억과 선호의 작성 언어에 적용하며, 기존 기억 본문과 답변 언어는 유지합니다.

### 영어 Gateway 키 Markdown

- 새 키의 일반·Instant 기본 Markdown을 영어로 발급합니다. 직접 작성한 키 지침은 원문을 보존하며 공통 지침을 영어로 제공합니다.
- 영준 키의 Markdown은 파일명과 상대 링크를 유지해 영어로 전환합니다. 이전 기본 문서는 `md_korean/docs/guideline/workspace/`에서 복구할 수 있습니다.

## 2026-12-23 (KST)

### 기억 문서 일괄 조회와 재사용

- Gateway 내장 markdown_document에 read_many를 추가했습니다. 주제 문서를 한 번에 최대 5개, 본문 합계 16,000자까지 읽고 누락과 오류는 파일별로 알려줍니다.
- Codex와 Antigravity 일반 대화에서는 같은 맥락에 남아 있는 최신 본문을 다시 보내지 않습니다. 문서 변경·삭제와 맥락 압축을 확인하고 필요할 때 다시 읽습니다.
- 기존 키와 신규 키의 공통 지침 및 기억 관리 문서에 일괄 조회 기준을 반영합니다. 기존 키가 삭제한 파일은 다시 만들지 않습니다.

### 최근 일반 대화와 토큰 상세

- 웹이나 Android 네이티브 앱을 열면 같은 키로 마지막 메시지를 보낸 일반 대화 중 계속 사용할 수 있는 대화를 엽니다. 고정 순서, 빈 대화, 자동 알림은 선택에 영향을 주지 않습니다. 해당 대화가 없으면 새 일반 대화를 엽니다. 특정 대화 링크는 우선합니다.
- 대화 목록에서 Instant 바로가기를 제거했습니다. 기존 기록과 백엔드 기능은 유지됩니다.
- 웹과 Android 네이티브 0.8.33에서 [↓ 출력 / ↑ 일반 입력 / C 캐시 입력]을 표시합니다. 캐시 입력이 0이면 C를 생략하고, 보고되지 않았으면 전체 입력과 ‘C 미집계’를 표시합니다. 토큰 표시를 누르면 모델, 주호출과 보조호출별 사용량, 캐시 적중률과 총 토큰을 확인할 수 있습니다. 추론은 출력에, 캐시는 전체 입력에 포함됩니다.
- 사용 시 확인이 필요한 복사 계정은 무인 예약으로 실행하지 않습니다.

### Codex 일반 대화의 보조 스레드 재사용

- 같은 대화의 예약 의도와 기억 선택에 쓰는 임시 스레드를 재사용합니다. 직전 답변과 새 요청을 전달하고, 문서 후보와 예약 선호는 변경될 때 갱신합니다.
- 보조 스레드가 16,000토큰에 도달하거나 30분간 유휴 상태이면 다음 판단에서 새로 구성합니다. 완료 요약에 이번 요청의 사용량만 합산합니다.

### 대화창 완료 요약에 토큰 사용량 표시

- 웹 대화와 Android 네이티브 앱 0.8.32에서 요청이 완료되면 `✓ 작업 · 완료 (N초)` 오른쪽에 요청 전체의 토큰 사용량을 `[↓ 출력 / ↑ 입력]` 형식으로 표시합니다.
- 메인 응답, 보조 요청, 서비스 전달·계획 하위 작업에서 공급자가 보고한 입력(캐시 포함)과 출력 토큰을 서버에서 합산해 제공합니다. 입·출력 토큰이 있는 10초 미만 짧은 답변에도 완료 요약과 토큰을 표시하며, 입·출력 토큰을 별도로 제공하지 않는 모델은 기존처럼 생략합니다.

### Codex 일반 대화의 토큰 사용량 최적화

- 요청 의도와 기억 선택에 쓰는 보조호출에서 기본 실행 지침을 줄이고 키의 AGENTS.md, 예약 목록과 도구 상세 규격을 제외했습니다.
- 주 모델은 선택된 문서의 본문과 개인 지침을 읽고 예약 도구로 등록·변경 결과를 확인합니다. 예약 처리에는 추가 모델 호출이 발생할 수 있습니다.
- 보조호출에서 보고된 입력·출력·캐시·추론 토큰을 구분해 기록합니다. 기존 키의 문서 및 Instant의 처리 방식은 유지했습니다.

### 신규 Gateway 키의 기본 지침

- 기본 발급 시 AGENTS.md에 행동 원칙을 두고 상세 지침 8개를 instructions/에 저장합니다. 사용자 지정 발급에도 상세 지침을 제공합니다.
- 기존 키에는 적용하지 않습니다. 재시작과 토큰 교체 시 수정하거나 삭제한 문서를 복원하지 않습니다.

### 주제 문서 선택과 날짜별 일지

- 주제 문서의 YAML description으로 기억을 고릅니다. 후보 문서 수나 길이가 한도를 넘을 때만 로컬 의미 검색과 키워드 검색을 사용합니다.
- 날짜별 일지는 계속 기록하고 설정에서 볼 수 있으며 자동 기억 후보에서 제외합니다. 웹과 Android 네이티브 0.8.31에서 설명 작성법을 확인할 수 있습니다.

### 주제별 장기기억

- 신규 Gateway 키는 여러 대화에서 사용할 사실과 결정을 knowledge/ 아래에 주제별 Markdown 파일로 기록합니다. 날짜별 일지는 memory/에, 업무별 선호는 preferences/에, 실행 절차는 instructions/에 보관합니다.
- 새 방식에서는 최상위 MEMORY.md 생성·이동 대상 지정·복원을 차단합니다. 기존 키와 서비스 전용 문서는 자동 변경하지 않습니다. 웹과 네이티브 앱 0.8.30에서 키에 맞는 저장 위치를 안내합니다.

### 신규 키 첫 설정과 일반 대화 기억 선택

- 신규 Gateway 키는 일반 대화와 Instant에서 첫 설정 카드 하나를 공유합니다. 제출하면 빈칸만 기본값으로 채우고, 다음에 하기를 선택하면 모든 항목에 기본값을 사용합니다. 기본값은 마루이, 사용자, 친절하고 상냥하게입니다. 나중에 설정의 대화 지침 및 장기기억에서 바꿀 수 있습니다.
- 일반 대화의 사전 판단에서는 요청 의도와 관련 기억, 캐시를 함께 선택합니다. 기억 후보는 파일명과 짧은 설명으로 전달하고 선택한 문서만 주 응답에 추가합니다. 정보가 부족하면 허용된 문서를 더 찾거나 필요한 내용을 질문합니다.
- Instant의 별도 초기화 판단 호출을 제거했습니다. 미사용 시간, 요약과 일반 대화의 백엔드 압축은 유지합니다.

### 대화 지침과 사용량

- 필요한 실행 안내와 도구 개발 규격을 선택해서 조회합니다. 반복 지침, 사전 판단 입력과 동일한 실패 소스의 재시도를 줄였습니다.
- 일반·Instant의 업무별 기억을 주제 문서에 기록하고 관련 문서만 읽습니다. 개인 지침과 세션 지침, 기존 기억 원문은 유지합니다.
- 웹과 네이티브 앱 0.8.28의 세션 정보에 캐시 재사용, 캐시 제외 입력, 모델 호출 횟수와 보조 요청을 구분해 표시합니다.

### 자명종의 예약 실행 내역과 저장공간 관리

- 웹과 네이티브 앱 0.8.27은 일반·Instant·서비스의 예약 결과를 자명종에서 모아 봅니다. 기존 예약 결과도 이관합니다. 성공·실패를 확인하고 읽음 처리, 선택·전체 삭제와 결과 파일 다운로드를 할 수 있습니다.
- 일반 대화를 종료하거나 삭제하면 등록한 예약은 독립적으로 유지됩니다. 실행 중인 작업은 종료 후 정리하세요.
- 일반 설정에서 세션별 저장량과 캐시, 생성 결과, 휴지통을 관리합니다. Task Runner의 상태 보기에는 워크스페이스 비우기와 복구할 수 없는 Ubuntu 디스크 초기화가 추가됐습니다. 파일 관리 권한이 필요합니다.
- 관리자 키 관리에서 운영 로그를 선택 정리하거나 추가 보관 기한을 설정할 수 있습니다.

### AI 작업 내역 펼쳐 보기

웹과 네이티브 앱 0.8.26부터 새 요청에 적용됩니다. 일반 대화와 Instant에서 답변 위의 ‘작업 내역 N건’을 누르면 AI가 사용한 도구와 작업 내용, 진행 보고를 순서대로 볼 수 있습니다. 서비스에 맡긴 작업도 원래 요청에 모입니다. 처음에는 접혀 있고 한 번 더 누르면 접힙니다. 대화를 다시 열면 내역은 유지되고 목록은 접힙니다. 건수에는 진행 보고도 포함됩니다. ‘접수’는 실행 요청을 받았다는 뜻입니다. ‘호출 완료’나 ‘실행 완료’가 표시돼도 실제 저장이나 기기 상태는 결과에서 확인하세요. 명령어 원문과 입력값, 도구 출력은 목록에 표시하지 않습니다. 내역이 없는 답변에는 버튼이 없습니다.

### 시각화 카드만 펼치기

웹과 네이티브 앱 0.8.25에서 AI 최종 답변 아래의 ‘펼치기’를 없애고 작성 시간과 복사 버튼을 유지했습니다. 시각화 카드가 여러 개라면 원하는 카드의 ‘펼치기’를 눌러 해당 카드만 크게 볼 수 있습니다. 뒤로 가면 입력값을 유지한 채 대화로 돌아옵니다.

### 흰 배경 테마 6종

**설정 → 테마 → 화이트**에서 코발트 블루, 에메랄드, 바이올렛, 라즈베리, 탠저린, 블루 라군을 선택할 수 있습니다. 흰 배경에 상단 고양이와 버튼은 선명한 색으로, 내 말풍선은 같은 계열의 옅은 색으로 표시됩니다. 웹과 MaruiAndroid의 서버 화면, 네이티브 앱 0.8.24부터 사용할 수 있습니다. 기존 테마와 시스템 설정은 그대로 유지됩니다.

## 2026-12-22 (KST)

### 새 예약 결과 알림 기본 켜짐

모든 Gateway 키에서 새 예약은 별도 질문 없이 결과 알림을 켭니다. 이번 예약에서 알림이 필요 없다고 요청하거나 예약 화면에서 **받지 않기**를 선택하면 끕니다. 기존 예약과 기기별 수신 설정, 방해 금지는 유지합니다. 웹과 MaruiAndroid의 서버 화면, 네이티브 0.8.22부터 예약 추가 화면에 **받기**가 미리 선택됩니다.

### AI 직접 알림과 예약별 알림 선택

작업 종류와 관계없이 요청한 완료 알림과 예약의 최종 알림을 받을 수 있습니다. 새 예약의 알림 여부가 정해지지 않았으면 대화에서 먼저 묻습니다. 백그라운드 작업의 종료 시점과 예약 도구의 지연 확인을 지원합니다. 웹, MaruiAndroid의 서버 화면과 네이티브 0.8.21에서 AI 직접 알림 및 예약별 받기 여부를 설정할 수 있습니다.

### 대화에서 요청한 Android 알림

일반·Instant 대화에 `send_notification`을 추가했습니다. 같은 키의 Android 앱에 한 턴당 한 건을 접수하며 대화별 푸시와 방해 금지, 소리, 미리보기를 적용합니다. 알림을 누르면 원래 대화가 열립니다. 서버 접수, 앱 조회용 저장과 실제 수신을 구분합니다.

### 알림 설정 항목 정리

**설정 → 알림 설정**을 알림 수신, Android 알림 종류, 소리와 미리보기, 알림 조건, 방해 금지로 나눴습니다. **방해 금지 사용**을 켜면 시작·종료 시간과 **직접 예약한 작업과 알림 허용**이 나타납니다. 이 예외를 켜도 **확인한 메시지 알림 생략**은 그대로 적용됩니다. 기존 설정값과 알림 발송 규칙은 유지됩니다. 네이티브 앱은 0.8.20부터 적용됩니다.

### 스마트홈 요청 전달 지침 정리

일반 대화와 Instant에서 기기 조회·제어·예약을 마루이 앱에 맡기도록 하던 공통 지침과 실행 안내를 삭제했습니다. 기기별 직접 연결 도구와 기존 예약, 외부 서비스 연결 설정은 유지됩니다.

### 알림 설정을 설정 첫 화면으로 이동

**설정 → 알림 설정**에서 기기 알림, 알림 종류, 소리, 미리보기와 방해 금지 시간을 관리합니다. 예약 메시지 사용, 대화에서 예약 관리 허용, 놓친 예약 처리, 재시도 횟수와 기록 보관 기간은 **설정 → 예약 및 자동 메시지 → 실행 설정**에 있습니다. 기존 설정값은 유지됩니다. 네이티브 앱은 0.8.19부터 적용됩니다.

### 대화 목록 바로가기

대화 목록 상단의 Instant와 일반대화 버튼은 배경이 투명합니다. 테마를 바꾸면 테두리 색도 바뀝니다.

### Android 일정과 도구 실행 알림

네이티브 0.8.14 및 MaruiAndroid 2.15부터 Google FCM을 지원합니다. **설정 → 예약 및 자동 메시지 → 알림 및 실행 → 이 기기에서 앱 알림 설정**에서 알림을 켜고 권한을 허용하세요. **Google FCM 등록됨**이 보이면 **테스트 알림**을 눌러 휴대폰 알림 창에서 확인하세요. 등록 전에는 약 20초마다 서버를 확인합니다. 일정, 예약 도구, 즉시 실행 도구, 승인 요청, AI 자율 발화 중 받을 종류를 선택하고 **저장**하세요. 즉시 실행 도구 결과는 기본으로 꺼져 있습니다. 알림을 누르면 대화가 열리며 승인 여부는 대화에서 직접 결정합니다.

구현 및 검증 기록

- Gateway는 설치별 토큰을 암호화하고 최근 1시간의 알림을 로그인한 앱에 제공합니다. FCM으로는 설치 식별자와 신호만 보냅니다. 웹 푸시와 이전 앱의 알림 조회 API를 유지합니다.
- 일반·Instant의 공통 AGENTS.md에 휴대폰 수신 확인 원칙을 한 번 병합합니다. calendar_create/update, schedule_tools와 tool_call 설명, 서비스 기본 지침과 기존 세션 실행 안내를 갱신했습니다. 첫 설정 절차와 호출 인자는 그대로입니다.
- 서버에서 키 격리, 재시도, 토큰 교체·해제, 일정·도구·승인 필터, 개인 지침 보존과 재시작을 검증했습니다. 데스크톱과 WebView 크기에서 알림 종류 저장을 확인했습니다. 두 앱의 모의 수신과 세션 이동, 네이티브 설정 저장도 검증했습니다. Firebase 실계정 발송, 실기기 수신과 절전 상태는 연동 후 확인해야 합니다.

### Instant 이전 대화 자동 불러오기

Instant는 최근 대화 30건부터 표시합니다. 맨 위까지 스크롤하면 읽던 위치를 유지하면서 이전 대화를 30건씩 불러옵니다. 불러오지 못한 경우에만 **이전 대화 불러오기 재시도** 버튼이 나타납니다.

### 대화창 팝업 크기 조정

대화 삭제 확인, 이름 변경, 태그 설정 등은 화면 가운데에 내용 길이에 맞춰 열립니다. 긴 내용은 창 안에서 스크롤하세요. 취소와 삭제 같은 버튼은 아래에 고정됩니다. 긴 문서 편집과 사진 확대는 기존 화면을 유지합니다.

### 대화 목록 하단에 로그아웃 고정

대화 목록 하단 오른쪽의 **로그아웃**은 목록을 스크롤해도 같은 위치에 있습니다. 설정 첫 화면에서도 **로그아웃**은 메뉴 아래에 고정됩니다. 네이티브 앱은 0.8.9부터 적용됩니다.

### 모델 작업 시간 연장과 Android 대화 조작

일반 대화와 Instant, Plan과 관리형 서비스에서 모델 실행 시간은 단계당 기본 15분입니다. 시간을 다 쓰면 대화의 **작업 시간 연장** 카드에서 **10분 연장** 또는 **종료**를 선택하세요. 연장한 시간을 다 쓸 때마다 다시 묻습니다. 카드가 발급된 뒤 5분 안에 선택하지 않으면 해당 단계를 종료합니다.

긴 답변이 갱신될 때 맨 아래에 있으면 마지막 줄을 계속 보여 주고 위로 올리면 읽던 위치를 유지합니다. 승인 카드로 이동하려면 **카드 보기**를 누르세요. 입력창의 **＋**를 누르면 바로 위에 사진·동영상과 파일 아이콘이 나란히 표시됩니다. 이미지 입력을 지원하지 않는 모델에서는 사진·동영상 선택이 비활성화됩니다.

도구, 서비스 러너, 영상 카드에서 **자동 승인**을 누르면 한 번에 적용됩니다. 적용 범위는 카드에서 확인하세요.

### 대화 중 승인 카드와 대기 시간

패키지 설치 등 도구 승인 대기를 90초에서 5분으로 늘렸습니다. Plan 단계에서 사용자 결정을 기다리는 시간은 실행 시간에서 제외됩니다. 웹과 Android에 승인 대기 건수가 표시됩니다. 네이티브 앱은 대화에서 바로 승인하거나 거절할 수 있고 입력창 위 **카드 보기**로 해당 위치에 이동할 수 있습니다.

### 공유 개선 요구사항

로그인 후 대화 상단에서 고양이 옆 **개선 요구!!** 말풍선을 누르면 모든 Gateway 키 사용자가 공유하는 목록이 최신순으로 열립니다. **개선 요구 작성**을 누르고 내용을 입력한 뒤 **등록**을 누르세요. 목록에는 글 번호와 내용, 등록 시각만 표시됩니다. 개인정보나 키는 적지 마세요.

### 대화 캘린더와 개인 일정

대화 오른쪽 위의 달력 아이콘을 누르면 이번 달이 열립니다. 작은 세로 화면에서는 대화 영역 전체를 사용하고, 가로 화면이나 펼친 폴더블에서는 오른쪽에 표시합니다. 날짜를 눌러 그날의 목록을 보고 ＋에서 개인 일정 또는 도구 실행 예약을 선택하세요. 오늘 버튼은 이번 달의 오늘로 돌아갑니다. 오른쪽으로 밀거나 뒤로 가기로 닫습니다.

개인 일정과 도구 예약을 각각 표시하거나 숨길 수 있습니다. 같은 Gateway 키를 사용하는 기기에서 선택을 공유합니다. 숨겨도 알림과 예약 실행은 유지됩니다. 열어 둔 달력은 약 10초마다 변경 사항을 확인합니다. 개인 일정 등록과 수정, 반복 회차 선택, Instant 알림 및 도구 예약 관리가 가능합니다. 세션 정보는 /status로 엽니다.

### Claude 요청 대기열

Claude 워커의 기본 동시 실행 한도를 4건에서 8건으로 늘렸습니다. 같은 세션의 이전 요청이 실행 중이거나 자리가 없으면 최대 60초 동안 기다립니다. 자리가 나면 바로 시작합니다. 기다리는 동안 취소한 요청은 실행하지 않습니다. 운영자는 `CLAUDE_MAX_CONCURRENT`로 한도를 조정하고 워커 로그에서 대기 사유를 확인할 수 있습니다.

### 파일 형식과 개수 제한 해제

일반 대화와 Instant에서 모든 확장자와 확장자 없는 파일을 첨부할 수 있습니다. 사진과 파일 개수 제한을 없애고 메시지당 총용량만 적용합니다. 설정 → 일반 옵션에서 1~500 MB로 조절하세요. 같은 키로 연결한 웹과 Android가 한도를 공유합니다. 원본은 ‘모든 파일’, 사진이나 영상의 장면 분석은 ‘사진·동영상’을 선택하세요.

### 넓은 화면에서 채팅창 너비 확대

PC에서 창을 넓히면 대화 내역과 입력창도 양옆 여백을 제외한 너비까지 늘어납니다. 화면을 분할하면 각 대화가 자기 창의 너비를 사용합니다. 기존 카드 너비 설정은 유지됩니다.

### 웹과 Android에서 실시간 작업 진행 확인

답변 위에 실행 단계, 경과 시간, 도구별 작업 상태를 표시합니다. 작업에서 완료 건수와 전체 건수를 알려 주면 함께 표시합니다. 중간 설명은 카드 밖에서 읽고, 완료된 답변과 시각화는 카드에서 확인하세요. 종료된 작업의 실행 취소 버튼이 남는 문제도 수정했습니다.

### 채팅 입력창에서 세션 정보와 사용량 열기

입력창에 `/`를 입력하고 `/status`로 현재 세션 정보를, `/usage`로 모델 한도를 확인하세요. 목록을 누르거나 방향키와 Enter를 사용합니다. 서비스 채널에서도 `/status`로 예약 목록을 열 수 있습니다. 채팅 화면에서 서버 안내, 세션 정보, 사용량 버튼과 Instant 안내 버튼 및 팝업을 제거했습니다.

### Claude Code 대화와 서비스에 공통 실행 기능 연결

Claude 전용 키로 장기기억, 연결 도구, 첨부, Plan, 서비스 위임, 예약, 추론 강도와 호환 API를 사용할 수 있습니다. 서비스별로 Codex 또는 Claude 모델을 선택할 수 있습니다. 실행 도구는 요청별 MCP 연결을 통해 Gateway의 권한 검사와 승인 절차를 거칩니다. 일반 대화는 Gateway에서 긴 기록을 요약합니다. 한도 정보는 Claude가 제공한 시점의 값입니다. Codex 자체 이미지 생성은 Claude에 포함되지 않습니다.

### Claude Code 본인 계정 로그인

키 발급 결과와 수정 화면에 소유자별 로그인 명령을 표시합니다. 서버에서 공식 Claude Code 로그인 후 일반 대화와 Instant에 해당 인증을 사용합니다. 로그인 프로필과 API 키 사용 경로를 분리했습니다.

### Claude Code 키 권한과 웹 채팅

관리자 키 관리에서 키를 발급하거나 수정할 때 모델 접근의 Claude Code를 선택하세요. 기존 키는 직접 허용해야 합니다. 채팅을 새로고침한 뒤 새 일반 대화의 모델 선택 또는 일반 설정의 Instant 모델에서 Sonnet, Opus, Haiku를 선택할 수 있습니다. Claude는 텍스트 대화 전용이며 첨부, Plan, 스킬·도구 실행은 지원하지 않습니다.

### 채팅에서 모델 한도 확인

채팅 오른쪽 위 세션 정보 왼쪽의 그래프를 누르면 현재 키에 허용된 Codex와 Antigravity의 계정 한도가 표시됩니다. 오른쪽 위에서 잔여량과 사용량을 전환하세요. 같은 모델 그룹이나 계정을 쓰는 다른 키의 사용분도 포함됩니다. 새로고침 시 최대 15초 전 조회 결과를 표시할 수 있습니다.

### 백엔드 관리 및 실행 환경 분리

Codex 대화 실행과 로그인을 전용 컨테이너로 옮겼습니다. 기존 인증 볼륨을 유지합니다. Claude Code 전용 컨테이너와 내부 텍스트 어댑터를 추가했습니다. 이후 같은 날 웹 채팅 연동을 추가했습니다.

### 대화 목록 상단에서 대화 선택

대화 목록 맨 위에 ‘Instant’와 ‘일반대화’ 버튼을 나란히 배치했습니다. 새 일반 대화는 ‘일반대화’로 시작하세요. 일반 세션 제목 옆의 ‘+’ 버튼은 제거했습니다.

## 2026-12-21 (KST)

### 이미 열려 있는 대화의 승인 화면 업데이트

앱에 이미 열려 있던 대화에서 이전 승인 화면이 보이면 ‘새 버전이 준비되었습니다’ 안내의 ‘새로고침’을 누르세요. 작성 중인 내용은 먼저 보관하세요. ‘나중에’를 누르면 현재 화면을 유지합니다. 안내가 보이지 않는 이전 앱 화면은 앱을 완전히 종료했다가 다시 열어 주세요. 승인이나 기기 명령을 다시 보낼 필요는 없습니다. 목록 조회 승인에서는 같은 대상이 두 번 표시되지 않으며, 원래 입력은 ‘기술 정보’에서 확인할 수 있습니다.

### 승인 카드에 작업 내용과 테마 색상 표시

도구 실행 승인과 계정 재승인 카드에서 대상과 권한을 확인하세요. 버튼 위에는 지금 실행할지, 남은 작업을 이어갈지, 연결만 갱신할지가 표시됩니다. ‘기술 정보’를 누르면 도구 버전, 필드 연결 또는 실행 요청 원문이 펼쳐집니다. 펼치거나 접어도 승인되지 않습니다. 채팅 테마를 변경해도 펼침 상태는 유지됩니다.

### 대화 복귀와 만료된 비밀값 재승인

앱으로 돌아오면 대기 중인 승인 카드를 다시 확인합니다. 90초가 지나 요청이 끝났다면 답변 아래 ‘새 재승인 카드 열기’를 누르세요. 대상과 계정을 확인하고 90초 안에 ‘연결만 재승인’을 누르면 연결만 갱신합니다. 이전 작업은 재개되지 않습니다. 기기 제어 등은 별도로 요청하세요. 승인 기록이 남아 있는 원래 대화에서만 열 수 있습니다. 거절·취소한 요청에는 표시되지 않습니다.

### 자동 로그인과 대화 복귀

- 인증 후 대화 화면을 열고 모델과 일반 설정을 병렬로 불러옵니다. 인증 만료와 일시적인 통신 오류를 구분합니다.
- 복귀 시 진행 중인 조회나 이벤트 수신을 유지하고 상태를 추가로 확인합니다. 완료된 답변을 반영한 뒤 늦게 도착한 응답은 무시합니다. 대기 상태에서 복귀할 때 대화 목록 갱신을 막던 오류도 수정했습니다.
- MaruiAndroid 2.14에서는 저장된 키로 인증할 때 로그인 양식을 숨깁니다. 모의 브라우저 테스트와 APK 빌드 및 서명 검증을 진행했습니다. 실제 기기의 복귀 시간은 측정하지 않았습니다.

### 채팅에서 비밀값 재승인 후 이어서 작업하기

일반 대화·Instant 또는 관리형 서비스에서 스킬을 수정하거나 변경된 도구를 사용할 때, 원래 채팅에 ‘비밀값 재승인’이 표시됩니다. 도구 버전, 대상, 계정 별칭, 전달 필드와 기존 승인 정책을 확인하고 ‘재승인하고 계속’을 누르면 같은 요청의 남은 작업을 이어갑니다. 별도 실행 승인은 그대로 적용됩니다. 거절하거나 90초 안에 승인하지 않으면 해당 연결을 갱신하지 않습니다. 계정이나 필드를 바꾸려면 도구 연결 관리를 이용하세요.

### 시각화 카드 떨림 수정

차트 아래의 목록 여백이 높이 계산에 번갈아 포함되고 빠지면서 내용이 위아래로 떨리던 문제를 수정했습니다. 이전 대화에 있는 카드도 다시 열면 적용됩니다.

### 실행 근거 확인과 단일 조회

일반 대화와 Instant에서 계획을 검토할 때 긴 결과의 앞뒤와 누락 범위를 확인합니다. 필요하면 같은 요청의 완료된 단계에서 빠진 구간을 한 번 더 읽습니다. 추가 분석에는 부족한 조건, 다른 분석 방법과 완료 기준을 사용합니다. 저장·제어를 다시 실행하지 않으며 기존 권한, 승인 및 변경 횟수 제한을 유지합니다.

자동 모드의 단독 조회는 읽기 전용 도구가 있는 관리형 서비스에 한해 간단한 계획을 사용할 수 있습니다. 검토 모델이 응답 재사용을 명시적으로 선택하고 Gateway가 Google Sheets의 단일 숫자 셀 조회, 도구 버전, 값과 응답을 확인하면 최종 종합을 생략할 수 있습니다. 승인·파일·검색·수정·불확실한 결과와 직접 켠 Plan은 기존 방식으로 처리합니다.

### 일반 대화와 Instant의 응답 준비 시간 단축

Codex에서 첫 설정을 미룬 경우 설정 재개 여부와 예약 의도를 함께 판단합니다. 설정을 재개하면 예약 후보를 폐기합니다. 키와 역할별로 보조 프로세스를 재사용하고 매번 격리 검사와 계정 확인을 거쳐 독립된 임시 스레드를 만듭니다. 요청 지표에 본 모델 호출 전 시간과 각 사전 판단 시간을 추가했습니다.

### 스킬 시험 범위와 실행 실패 진단

일반·Instant·관리형 서비스에서 스킬을 개발하거나 수정하면 에이전트가 합성 시험별 SDK 호출과 모의 보안 필드 사용 여부를 확인합니다. `test_coverage`에 시험 번호와 선언된 이름만 기록하며, 거절 사례에서만 사용했거나 확인할 수 없는 경로를 구분합니다. 호출 기록만으로 기능 성공을 보장할 수 없습니다.

대화 중 실행한 스킬이 `ok: false`를 반환하면 실행 상태는 유지하고 모델에 `_gateway_review`를 전달합니다. 같은 대화와 도구 버전의 시험 기록이 있으면 함께 보여 줍니다. 이전 요청의 실패 건수는 서로 다른 입력을 포함할 수 있습니다. 모델이 예상한 거절과 처리 실패를 구분하고 코드, 전달 경로, 의존성 버전 등을 비교해 기존 수정 절차로 검증합니다. 다른 형식의 결과도 요청의 성공 조건과 대조합니다. 이 안내가 자동 재실행이나 추가 권한을 부여하지 않습니다. 승인 거절이나 외부 처리 여부가 불명확하면 멈춥니다. 예약·백그라운드·카드 실행에는 대화 중 진단을 추가하지 않습니다.

### 도구 정의 자동 보정과 SDK 코드 복구

일반·Instant·관리형 서비스에서 새 도구를 개발할 때 누락된 이름·설명과 스킬 문서 형식, 입출력 스키마, 의존성 표기, SDK 모의 응답, 보안 입력 필드를 보정합니다. 필요한 경우 도구를 쓸 수 없는 보조 모델에 누락된 소스·시험·모의 응답 등 한 항목만 요청합니다. 보정한 정의는 원래 검사와 합성 시험을 통과해야 합니다. 패키지 관리자·이름·버전 고정 조건을 유지하고 설치 승인을 따릅니다. 새 SDK 권한, 비밀값, 영구 계정 연결을 만들지 않습니다. 승인 거부와 지원하지 않는 설정은 중단합니다.

저장한 AI 단독 SDK 도구의 대화 중 코드 예외나 잘못된 응답은 기존 합성 시험과 규격에서 만든 추가 입력으로 검증합니다. 재현되면 소스만 수정합니다. 실제 호출 인자와 응답, 계정 값은 수정 모델에 보내지 않습니다. 예약·카드·실시간 영상, 공유 소스, 보호 도구, 권한·승인 오류, 재현되지 않은 오류는 이 경로에서 수정하지 않습니다. tool_sdk_repair_ready는 수정본을 검증해 저장했다는 뜻입니다. 원래 작업은 반복하지 않습니다. 이미 발생한 효과를 확인한 후 새 요청에서 최신 버전과 승인 조건을 확인하세요.

### 대화 첨부와 결과 파일

- 일반·Instant에서 문서·코드·오디오·압축 파일을 각 50 MiB, 사진·동영상 포함 한 메시지에 최대 10개까지 첨부합니다. 이미지 합계 4프레임, 압축 해제 합계 256 MiB와 4,096항목까지 지원합니다.
- 현재 요청의 원본을 허용된 도구에서 읽어 새 파일로 가공할 수 있습니다. 이전 첨부는 같은 대화에서 50 MiB까지 다시 읽습니다. 표시할 미리보기와 카드는 따로 남기고 다운로드가 6개 이상이면 ZIP으로 묶습니다. 같은 파일명에는 번호를 붙입니다.
- 일반 대화를 명시적으로 종료하거나 세션을 삭제할 때, Instant 기록을 삭제할 때 사용자 원본과 생성 결과 파일이 함께 삭제됩니다. 필요한 파일은 미리 내려받으세요. 대화 전환과 유휴 상태에서는 파일을 유지합니다.

### 첨부 암호의 로컬 처리와 개발 오류 자동 수정

일반·Instant에서 로컬 첨부 파일의 암호는 보안 입력으로 받고 매번 실행 승인을 받습니다. 도구 개발 시 requests.attachment_contract를 참고해 gateway.file.input과 binding=attachment인 password 필드, 공개 문자열 대상을 선언하세요. 로컬 도구에는 gateway.runtime, gateway.progress, gateway.attachment만 추가할 수 있습니다. 컨테이너의 외부·LAN 통신과 소켓 생성을 차단합니다. gateway.network를 이미 선언한 도구의 권한과 승인 조건은 유지됩니다.

build·submit의 자동 수정은 제출별로 정의·시험 예시·소스가 한도를 공유합니다. 기본 3회이며 0~5회로 설정합니다. 누락된 대상 필수 지정, 로컬 암호의 레이블·용도, 객체 형식, 명시된 네트워크의 오프라인 모의 설정처럼 확정할 수 있는 항목만 자동 보정합니다. 권한·보안 범위를 변경하거나 실제 작업을 재실행하지 않습니다. 관리형 서비스의 승인된 SDK 소스는 자동 수정하지 않습니다. 대화를 다시 열어도 제출 순서와 실제 수정 횟수, 한도, 검증 결과 또는 중단 사유를 확인할 수 있습니다. 개발 결과의 development 또는 detail.development로 단계별 횟수를 확인합니다. 정의 오류의 detail.path와 hint는 수정할 항목과 방법을 알려 줍니다.

### 이전 첨부파일의 첫 보안 입력

- 일반·Instant에서 이전에 첨부한 암호화 엑셀에 아직 비밀값이 연결되지 않은 경우에도 보안 입력을 요청할 수 있습니다. 같은 대화에서 원본을 확인하고 사용할 수 있는 비밀번호 도구와 고정 대상이 하나면 임시 입력 카드를 엽니다. 여러 후보가 있거나 도구가 없는 경우에는 파일 부재와 구분해 안내합니다. 저장과 실행 승인은 기존 절차를 따릅니다.

### 대화 대상별 임시 비밀값

- 일반 대화와 Instant의 보안 입력에서 첨부파일 또는 지정한 대상에 임시 비밀값을 연결합니다. 보관함과 분리해 암호화하며 실행마다 승인합니다. 원래 업로드나 대화 기록을 삭제하면 연결한 값도 삭제합니다. 복제·예약·서비스에 상속하지 않습니다.
- 기존 계정 연결은 그대로 유지합니다. 같은 도구의 버전이 바뀌어도 임시 입력 형식과 대상이 호환되면 새 버전 사용을 승인하고 원래 첨부로 이어갈 수 있습니다. 영구 계정의 이전 첨부 재사용 조건은 그대로 적용됩니다.

### 스킬 시험 오류와 자동 수정

- 스킬의 합성 시험이 실패하면 최초 실패한 시험과 원인, 마지막 검증 결과, 자동 수정 상태를 구분해 안내합니다. 자동 수정 모델은 한 번에 최대 90초 동안 응답을 기다립니다. 도구별 검증 시작 후 180초 안에서 수정과 재검증을 진행하며, 대화에 남은 시간이 짧으면 더 일찍 중단합니다. 검증에 실패하면 기존 버전을 유지합니다.
- 일반 대화와 Instant에서 같은 소스를 다시 보내도 추가 시험을 수행합니다. 추가 시험용 모의 응답은 기존 시험이나 저장된 설정에 적용하지 않습니다. 실제 계정과 첨부 파일은 합성 검증에 사용하지 않습니다.

### 스킬 검색·편집과 실행 이력

- 일반 대화와 Instant에서 설명으로 스킬을 찾고, 연결된 비활성 기능도 실행하지 않고 수정할 수 있습니다. 개별 도구 복원은 지침과 참조 파일을 유지합니다. 내 스킬에서 깨진 상대 링크와 JSON 입력 예시 경고를 확인하세요.
- 세션 스킬에서 지침 전용 스킬을 직접 등록하고 같은 이름이 있으면 다른 표시 이름을 지정할 수 있습니다. 사용자 파일 26개를 담은 마루이 백업을 다시 가져올 수 있습니다.
- 검토·전달 대기 중인 예약 결과를 보존합니다. SDK 사용 기능에도 기존 자동 로드 기준을 적용합니다. 이전 도구 버전 정리를 켜면 삭제 날짜가 확인되는 비공유 AI 개발 기능의 실행본은 삭제 후 30일부터 정리 대상입니다. 보호·참조 버전과 스킬 전체 이력은 유지합니다.

### 대화창 카드 외곽과 보안 입력 제목

- 대화창 카드는 같은 테두리와 배경, 둥근 모서리와 안쪽 여백을 사용합니다. 계정 연결을 요청하는 카드에는 자물쇠 아이콘과 ‘보안 입력’ 제목이 표시됩니다. 도구와 연결 대상을 확인하고 ‘보안 입력 열기’를 누르세요. 비밀값은 채팅 메시지에 입력하지 마세요.

### 보안 입력 후 첨부 파일 유지

- 보안 입력을 마치면 연결된 도구가 원래 요청의 첨부로 작업을 이어갑니다. 이전에 이 단계에서 중단됐다면 같은 대화에서 파일을 다시 올리지 않고 이어서 처리해 달라고 요청하세요. 기존 보안 카드의 도구와 연결이 유지된 경우 이전 엑셀 파일 하나를 선택해 다시 사용할 수 있습니다. 승인 화면에서 파일명과 실행 대상을 확인하세요.
- 이미 끝난 요청은 자동으로 다시 실행하지 않습니다. 영구 계정 연결의 경우 대화 맥락 초기화, 보안 연결 또는 도구 버전 변경 후에는 이전 첨부를 사용할 수 없습니다.

### 스킬 작성과 수정 안내

- AI가 스킬을 만들거나 고칠 때 사용 조건과 권한, 절차, 입력 예시와 예상 결과, 실제 적용을 확인하는 방법과 오류 대응을 함께 작성하도록 안내합니다. 지침만 필요한 스킬은 요청과 처리 예시로 설명합니다.
- 기본 제공 Terminal과 웹 검색 지침에 호출 예시와 검증 방법을 보완했습니다. 기존에 저장한 스킬은 그대로 유지합니다. 설정 → Tool 및 Secret → 스킬 라이브러리 → 내 스킬에서 SKILL.md와 변경 이력을 확인할 수 있습니다.

### 비밀번호가 설정된 엑셀 첨부

- 열기 비밀번호가 설정된 엑셀(.xls, .xlsx)도 파일당 10MB까지 원본 그대로 첨부할 수 있습니다. 업로드 시 내용을 열거나 미리보기를 만들지 않습니다. 파일을 열려면 보안 입력과 암호화된 원본 읽기를 지원하는 스킬을 연결하고, 해당 스킬을 사용할 요청에 파일을 첨부하세요. 비밀번호는 채팅에 쓰지 마세요.
- 일반 대화와 Instant의 파일 조회에서는 보호 상태만 확인합니다. gateway.file.input을 사용하는 도구는 현재 요청에서 파일명이 유일한 암호화 엑셀을 바이트 단위로 나누어 읽을 수 있습니다.

### 스킬 파일과 기존 실행 버전

- 일반 대화와 Instant에서 사용 중인 스킬도 수정할 수 있습니다. 기존 카드와 영상, 예약과 지정 후속 단계는 원래 버전을 사용하고 새 호출에는 변경한 버전이 적용됩니다. 검증 및 최적화에서 보존할 실행 소스와 정리 가능한 용량을 확인하세요.
- 내 스킬의 내려받기 아이콘은 표준 ZIP을 만듭니다. 마루이에서 다시 설치할 때 실행 설정도 필요하면 **마루이 백업**을 사용하세요. 계정과 승인 내역은 제외됩니다. 같은 스킬을 다시 설치하면 해당 스킬의 수정 승인을 세션별로 다시 받습니다.
- SKILL.md만 있는 지침 스킬도 대화에서 만들고 등록할 수 있습니다. 외부에서 가져온 미연결 스크립트는 필요한 동작을 대화에서 설명하고 연결을 요청하세요.

### 일반 대화와 Instant의 기본 답변 형식

- 일반 대화와 Instant에서는 첫 줄에 핵심 답을 짧은 한 문장으로 제시합니다. 세부 설명이 필요하면 그 아래에 요청한 항목별로 번호를 붙여 구체적으로 설명하고 항목 사이에 한 줄을 띄웁니다. 이번 요청이나 대화 지침, 개인 설정에서 지정한 형식이 우선합니다.
- 기존 키와 새 키에 공통 지침을 한 번씩 적용합니다. 기본 답변 카드에서 빈 줄로 구분한 번호 목록은 글자 크기에 맞춰 한 줄 간격으로 표시합니다.

### 일반 대화와 Instant 최종 답변 카드

- 일반 대화와 Instant에서는 진행 상황은 텍스트로, 최종 결과는 카드로 표시합니다. 짧은 답변과 표는 기본 답변 카드에서 읽고 ‘펼치기’로 전체 화면에서 확인할 수 있습니다. 시각화 카드나 예약 결과 카드가 있으면 해당 카드를 그대로 사용합니다. 추가 질문과 승인은 기존 방식으로 진행합니다. 이전 대화의 일반 답변도 다시 열면 카드로 표시됩니다.
- 기본 답변 카드에도 채팅창의 카드 너비와 글자 크기 설정이 적용됩니다.

### 채팅창 카드 글자 크기 조절

- 설정 → 화면 → 채팅창에서 카드 글자 크기를 12~24px로 조절합니다. 미리보기와 열려 있는 카드에 바로 적용되며 이 브라우저나 앱에 저장됩니다. 대화 본문 크기와 카드 입력은 유지됩니다.
- 처음에는 화면 글자 크기를 따릅니다. 따로 설정한 뒤 ‘화면 글자 크기 따르기’를 누르면 다시 연동됩니다.

### 도구 HTML 카드 표시 복구

- 일반 대화와 Instant에서 도구가 HTML을 반환했지만 카드 표시 지시가 잘못된 경우, 같은 요청에서 만든 HTML로 표시 방법을 다시 확인합니다. 이 과정에서 검색이나 저장을 다시 실행하지 않습니다. 파일만 요청한 경우에는 미리보기를 열지 않습니다.

### 개인별 응답 형식과 HTML 카드

- 일반 대화와 Instant의 최종 정리에서도 해당 키의 USER.md와 현재 요청을 반영합니다. 이미 첨부된 HTML을 재사용하며 카드 표시를 위해 외부 작업을 반복하지 않습니다.
- 출력 규격에 문자열 html을 선언한 연결 도구는 결과를 기다려 같은 답변에 표시할 수 있습니다. 새 서버 작업이나 기기 제어 권한은 부여하지 않습니다.

### 스킬 라이브러리 통합

- 설정 → Tool 및 Secret → 스킬 라이브러리에서 내 스킬·세션 스킬·실행 도구를 함께 관리합니다. 스킬별 실행 기능은 각각 DB에 도구로 등록됩니다.
- 일반·Instant는 신규 스킬을 세션에서 먼저 사용합니다. AI가 개발·확장·라이브러리 등록을 결정하면 작업 전에 대화에 알립니다. 세션의 스킬 전체를 등록할 때 기존 기능의 ID와 버전을 유지합니다.
- 사용자 설치·기본 제공 스킬의 수정은 세션별로 스킬당 한 번 승인합니다. 같은 세션의 후속 요청에도 유지되며 세션 종료·삭제나 Instant 기록 초기화 때 만료됩니다. 그 외의 소스 수정은 자율 처리합니다. 계정·설치·실행 조건은 유지합니다.
- AI가 개발한 라이브러리 스킬에 최적화를 적용합니다. 일반·Instant의 연결된 실행 도구는 직접 예약할 수 있습니다. 서비스 세션의 기존 개발·승인 방식은 유지합니다.

## 2026-12-20 (KST)

### 일반 대화와 Instant 첨부 형식 21종 추가

- 웹과 Android 채팅의 ＋ 메뉴에서 문서·코드·오디오·압축 파일을 선택합니다. 기존 파일당 10MB와 한 메시지당 4개 제한을 유지합니다.
- UTF-8 텍스트와 코드(txt, md, csv, tsv, json, log, yaml, yml, xml, py, js, html, css, java, kt)는 본문을 읽습니다. 문서(pdf, doc, docx, hwp 5, hwpx, xls, xlsx, ppt, pptx)는 글자와 표에서 추출한 내용을 읽습니다. 서식과 그림은 생략될 수 있고 스캔본의 글자 인식은 지원하지 않습니다. 오디오(mp3, wav, m4a)는 길이·코덱 등 파일 정보만 확인하며 음성을 전사하지 않습니다.
- 압축 파일(zip, 7z, rar, tar.gz)은 내부 목록과 UTF-8 텍스트를 읽습니다. 압축 해제 후 합계 64MB, 최대 1,024개 항목까지 지원합니다. 암호·분할 압축·링크는 지원하지 않습니다. ZIP은 저장 또는 Deflate 방식만 지원합니다. 파일 안의 코드와 매크로는 실행하지 않습니다.

## 2026-12-18 (KST)

### 가계부 거래원장 행 부족 처리

- 행 확장을 지원하는 가계부 스킬은 승인한 거래를 저장할 때 거래원장에 빈 행이 없으면 한 행을 추가합니다. Google Sheets MCP의 행 추가 지원과 문서 편집 권한이 필요합니다. 행만 추가된 경우에는 저장 완료로 처리하지 않습니다. 서식과 데이터 유효성 검사를 이어받고, 중복과 빈 행을 다시 확인한 뒤 기록합니다. 승인 전이나 복원 중에는 확장하지 않습니다. 권한과 API 오류는 구분해 안내합니다.

### Gateway 예약 자동 실행

- 기존 예약과 신규 예약의 등록, 수정, 정기·일회 실행 및 지금 실행에서 사용자 승인 요청을 없앴습니다. 도구 최초 실행, 연결된 계정 사용, 검토 후 새 입력과 후속 도구, 안전한 읽기 재시도에도 적용합니다.
- 예약 편집에서 승인 방식과 대기 시간 선택을 없앴습니다. 기존 권한, 명시적 차단, 파일 변경 허용 여부와 중복 실행 방지는 유지합니다. 필수 입력이 없으면 실행을 중단합니다. 예약 외의 도구 승인 설정은 그대로입니다.

### 예약 실행 결과를 쉬운 말로 안내

- AI와 서비스 응답, 도구 검토는 핵심 결과와 의미를 먼저 설명하고 명령 접수와 실제 상태를 구분합니다. 기존 키와 신규 키에 같은 안내를 적용합니다.
- 검토를 끈 직접 실행도 완료 후 원래 대화의 모델이 결과만 설명합니다. 모델 사용량이 발생합니다. 설명이 지연되거나 실패하면 확인 가능한 값으로 안내하고 도구를 다시 실행하지 않습니다. 단순 메시지와 첨부 파일은 그대로 유지합니다.

### 분할 화면의 대화 목록

- 양쪽 창 어디에서든 대화 목록 바깥을 누르면 목록만 닫힙니다. 같은 터치로 다른 버튼이 실행되지 않습니다.

### 채팅 상단 고양이

- 테마의 강조색에 맞춰 색이 바뀌는 고양이를 다시 표시합니다. 고양이를 눌러 새 대화나 Instant로 이동하는 동작은 그대로입니다.

### 모든 Gateway 예약 결과를 Instant에서 확인

- 단순 메시지와 서비스 채널, 상태 조회, 도구 직접 실행을 포함한 예약 결과를 같은 키의 Instant에 예약 실행 카드로 한 번 전달합니다. 원래 대화의 권한과 승인 요청, 세션별 푸시 설정을 유지합니다.
- 기존 수신처 설정은 다음 실행부터 Instant로 통일합니다. 전달 실패 시 실행 기록에서 Instant에 저장된 결과만 다시 보낼 수 있습니다. 이미 전달된 과거 메시지는 이동하거나 다시 보내지 않습니다.

### 도구 작업 카드 위치

- 대화에서 실행한 도구의 진행 상태와 완료 결과를 해당 답변 아래에 표시합니다. 새 메시지를 보내거나 대화를 다시 열어도 기존 카드는 원래 위치에 남습니다. 도구 목록에서 직접 실행한 작업은 실행 시각을 기준으로 표시합니다.

### 예약 실행 카드와 원래 대화로 이동

- 일반 대화에서 예약한 AI 작업과 서비스의 최종 응답을 Instant에 한 번 전달합니다. 실행 지침과 승인 범위는 원래 대화와 서비스에서 유지합니다. Instant 자체 예약은 같은 대화에 한 번만 표시합니다.
- ‘예약 실행’ 아래에 응답과 ‘대화창으로 이동’을 표시합니다. 카드의 연결 정보는 실행 기록과 별도로 보관합니다. 기존 메시지는 출처가 확인되는 경우에만 같은 위치에서 카드로 표시합니다. 원래 대화가 삭제되면 이동할 수 없는 이유를 안내합니다.
- 단순 알림과 서비스 채널의 수신 위치, 도구별 수신 설정과 승인 흐름은 유지합니다. 실제 작업을 다시 실행하지 않고 카드와 첨부 파일을 복원합니다.

### 복수 예약과 선택형 결과 검토

- 일반·Instant에서 시각과 동작이 다른 서버 예약을 한 요청으로 등록하고 대화에서 각각 확인합니다. 마루이 앱 위임과 지정 도구의 예약을 구분합니다. 분 단위 간격 반복과 실행 시각 입력을 지원합니다.
- 기존 도구 직접 실행을 유지하고 모델 검토, 실행 조건에 따른 후속 도구 선택과 공개 검색, 추가 실행 한도를 예약별로 설정합니다. 결과가 불확실하면 후속 실행을 중단합니다. 미리 승인하지 않은 입력과 재시도는 사용자 승인을 요청합니다.

### 도구 등록 직후 조회와 실행

- 일반·Instant와 관리형 서비스에서 방금 등록한 도구도 같은 요청에서 검색하고 상세 조회할 수 있습니다. 실행을 요청한 경우 계정과 실행 승인을 확인한 뒤 한 번만 실행합니다. 합성 시험 통과와 실제 실행 결과는 구분합니다. 관리형 서비스에서는 연결된 도구의 최근 버전 이력을 조회하고 수정 직후에도 진행 상황을 보고할 수 있습니다. 채널 연결, 사용 중지, 승인 미성립, 지원하지 않는 관리 작업과 호출 목록 변경을 구분해 안내합니다.

### 실행 도중 공개 검색 선택

- 최초 계획에 검색이 없어도 일반 대화와 Instant에서 실행 결과를 검토할 때마다 현재 키와 세션 지침, USER.md의 검색 도구 선호와 한도, 채널에 연결된 검색 수단을 다시 확인합니다. 모델이 필요한 공개 검색을 추가하고 Gateway가 검색어와 연결 상태, 권한을 검증합니다. 검색을 금지한 요청은 그대로 따릅니다.

### 실행 결과 검토와 계획 수정

- 일반 대화와 Instant에서 실행 계획의 각 작업 묶음이 끝나면 모델이 결과가 충분한지 확인합니다. 필요하면 공개 자료를 검색하거나 실패 단계를 재시도하고 남은 계획을 수정합니다. 검색 도구와 계정의 기존 승인 조건은 유지됩니다. 도구 없는 추가 분석과 허용된 공개 검색 외에 실행 내용을 바꾸거나 다시 실행할 때는 변경 승인을 요청합니다. 취소해도 끝난 작업은 유지됩니다. 대화에서 계획 검토 기록을 펼쳐 변경 사유를 확인할 수 있습니다.

### 시각화 카드가 열린 뒤 완료 안내

- 카드 생성과 화면 표시를 구분하고, HTML 카드와 이미지가 열릴 때까지 답변 및 완료 안내를 보류합니다. 생성에 실패하면 오류를 표시합니다. 표시 오류는 같은 카드에서 다시 불러올 수 있습니다.
- 일반·Instant·서비스의 카드 작성 지침과 파일 첨부, 카드 도구 설명을 갱신했습니다.

### 도구 수정 검증과 실패 안내

- 전체 일치 검사와 별도로 동적 결과의 필수 경로와 자료형을 검사하고 Python의 연속 모의 호출을 검증합니다. 실패한 시험 구분과 필드 위치를 값 없이 알려줍니다.
- 관리형 서비스는 공유 소스와 오래된 모의 응답을 함께 검증해 한 번에 저장할 수 있습니다. 기존 시험과 권한을 유지하고 일반·Instant·서비스 및 개발 에이전트 안내를 갱신했습니다.

### 도구 관리 화면 개편

- 라이브러리, 세션 도구, 공용 도구, 설치 관리, 검증 및 최적화, 기본 설정으로 나눴습니다. 검색과 필터, 정렬, 출처별 보기, 개별 메뉴와 선택 검증을 추가했습니다. 기존 키 기본값과 대화·서비스별 설정을 유지합니다.
- 세션 도구를 소스 검토와 승인 후 등록할 수 있습니다. 일반·Instant 또는 원래 서비스에 연결하며 기존 스킬을 덮어쓰지 않습니다. 사용하지 않는 도구와 같은 버전의 도구는 검토 목록에서 확인할 수 있습니다.

### Task Runner 파일 작업 메뉴

- 파일 정렬을 휴지통 왼쪽의 세 줄 아이콘으로 옮겼습니다. 버튼 아래에서 이름순, 큰 파일순, 최근 수정순을 선택하고 현재 정렬 방식을 확인할 수 있습니다.
- 파일 탐색기의 작업 버튼을 아이콘으로 바꿨습니다. 말풍선으로 대화에 첨부하고, 삭제는 확인 후 휴지통으로 옮깁니다.
- 파일이나 폴더를 우클릭하거나 길게 눌러 작업 메뉴를 열 수 있습니다. 행 오른쪽의 ⋯와 키보드 Shift+F10도 지원합니다.

### Secret 및 Key 보관함

- 비밀값 목록, 도구 연결 관리, 사용 현황으로 구성했습니다. 도구 연결 관리에서 계정과 대상 ID, 사용 범위, 승인 방식을 함께 수정합니다. 대상이나 범위를 옮기면 기존 예약은 보류됩니다. 도구 없이 먼저 등록하고 연결할 때 같은 종류의 필드를 직접 지정할 수 있습니다.
- 연결별 승인 방식을 한꺼번에 변경하거나 연결을 해제할 수 있습니다. 사용 현황에서 마지막 사용 시각과 연결된 예약, 계정 연결이 필요한 예약을 확인합니다.

### Runner 상태 보기

- 일반 대화와 Instant의 Ubuntu Runner 연결 스위치를 일반 & Instant 대화 세션에서 Task Runner → 상태 보기로 옮겼습니다. 각 연결 상태 오른쪽에서 바로 변경할 수 있습니다.
- Task Runner의 파일 탐색기 위에 상태 보기를 추가했습니다. 가로 막대로 디스크 사용률을 보고 사용 가능한 용량과 채널별 연결 설정을 확인합니다.
- Tool Runner에서 도구 실행 환경 메뉴와 개별 환경 삭제 버튼을 빼고 실행 현황에 원형 차트를 추가했습니다. 공용 슬롯 사용량과 내 키의 대기 건수, 최장 대기 시간을 10초 간격으로 갱신합니다.

### 일반·Instant 스킬 수정 승인과 전체 복원

- 가져온 스킬, 직접 작성·기본 제공·출처 미확인 스킬의 변경을 요청별로 한 번 확인합니다. 같은 목적과 영향 범위에서 파일을 함께 고치고 검증합니다. 일반 도구의 자율 수정과 관리형 서비스의 기존 동작은 유지합니다.
- 설정 → 스킬 관리에서 출처와 적용 범위를 보고 스킬 전체를 복원합니다. v53 전환 시 현재 저장본을 기준으로 이력을 시작합니다. 도구 최적화의 이전 버전 정리와 실행 환경 정리를 분리했습니다.

### Tool 및 Secret

- 설정에서 화면을 세션 관리 바로 아래로 옮겼습니다. 외부 서비스 관리의 이름을 Tool 및 Secret으로 바꾸고 도구 관리와 스킬 관리 아래에 두 항목을 추가했습니다.
- Secret 및 Key에서 비밀값 보관함을 바로 열어 계정 연결과 승인을 관리합니다. 저장한 비밀값의 원문은 표시하지 않습니다.
- Gateway SDK에서 내장 SDK를 선택하면 설명과 정책을 표로 볼 수 있습니다. 최초 실행 승인 설정과 승인된 패키지는 도구 관리에 있습니다.

### 도구 관리와 실행환경 관리

- 넓은 창에서 Task Runner와 Tool Runner를 열면 예약 및 자동 메시지처럼 왼쪽에 하위 메뉴, 오른쪽에 선택한 내용이 나옵니다. 화면 너비가 바뀌어도 파일 탐색기의 위치와 검색어, 접속 채널, 정렬을 유지합니다.
- 도구 관리의 전체 검증과 새로고침을 제목 오른쪽 아이콘으로 옮기고 도구 수 아래 설명을 줄였습니다.
- 설정의 실행환경 관리에서 Task Runner를 선택하면 파일 탐색기와 폴더별 용량을 열 수 있습니다. 접속 채널과 파일 정렬은 탐색기에서 선택합니다. Tool Runner에서는 공용 슬롯의 실행 현황을 확인합니다.

### 관리형 서비스에서 연결된 도구 수정

- 서비스의 등록 도구와 세션 도구도 일반·Instant처럼 별도 소스 승인 없이 조회·수정합니다. 세션 도구 복원, Python·JavaScript 및 패키지 변경을 지원합니다. 새 패키지 설치, 신규 등록·연결, 계정과 실제 실행의 승인 조건은 유지합니다.
- 공유 파일과 포함 파일을 함께 수정하고 영향받는 도구를 모두 검증해 한 번에 저장합니다. 수정 직후 다시 조회하거나 같은 스킬의 여러 도구 중 지정한 버전을 실행할 때의 오류도 고쳤습니다.

### 채팅 드롭다운 애니메이션

- 설정과 예약 등의 선택 목록과 대화 더보기(⋯), 첨부(+) 메뉴가 아래로 펼쳐지고 위로 접히면서 부드럽게 멈춥니다. 기기에서 동작 줄이기를 켜면 애니메이션을 생략합니다.

### 세션 도구 수정과 실행

- 일반·Instant·관리형 서비스에서 라이브러리 전환 없이 기존 도구를 수정하고 모의 시험 후 새 버전으로 실행합니다. 진단, 사용량과 버전 조회, 복원, 소스 내보내기, 사용 중지와 로드 설정도 지원합니다. 관리형 서비스는 승인한 서비스 SDK를 사용할 수 있으며 세션 도구 20개 제한을 해제했습니다.
- 수정 실패 시 기존 버전이 유지됩니다. 계정 연결을 보존하며 변경된 코드가 계정을 사용하기 전에 보관함에서 다시 확인합니다.

### Codex 대기와 요청별 오류 처리

- Codex의 정상 대기 이벤트를 처리하고 미지원 도구를 호출한 요청만 중단합니다. 응답 중단 시 다른 대화의 연결을 유지합니다. 시간차 기기 제어는 앱에 해당 기능이 있을 때 한 번에 맡기고, 전송 결과와 최종 상태를 구분하도록 안내합니다.

### 대화 목록에서 태그 위치 변경

- 태그를 일반 세션 위로 옮겼습니다. 고정된 세션이 있으면 그 아래에 태그가 표시됩니다.

### 두 대화 나란히 보기

- 대화 목록이 왼쪽에만 열릴 때 다른 대화의 ⋯ 메뉴에서 ‘화면 분할’을 누르면 선택한 대화가 왼쪽, 기존 대화가 오른쪽에 열립니다. 가운데 ↔로 위치를 바꾸거나 세션 정보 옆 ×로 한쪽 창을 닫을 수 있습니다. 창을 닫아도 대화 기록은 유지됩니다.

### 세션 도구 소스 조회와 라이브러리 전환

- 기존·신규 세션 도구를 원래 대화에서 조회하고, 설치를 요청하면 저장된 코드와 시험을 검증해 전환합니다. 일반·Instant는 두 채널에, 관리형 서비스는 승인한 서비스에만 연결합니다. 이름이 겹치면 기존 항목을 보존하고 새 스킬 이름을 선택할 수 있습니다. 전환 중 실제 작업은 실행하지 않습니다. 보관함 연결은 유지되며 다시 확인해야 합니다.
- 라이브러리를 저장할 때 다른 세션의 보관함 연결이 삭제되던 문제를 수정했습니다.

### 화면 너비에 따른 설정 첫 화면

- 설정을 열 때마다 좁은 화면에서는 설정 목록부터 보여 줍니다. 넓은 화면에서는 왼쪽에 목록을 표시하고 오른쪽에 세션 관리의 ‘일반 설정’을 엽니다.

### 세션 도구 다시 사용하기

- 같은 대화에서 만든 세션 도구를 다음 메시지와 보안 입력 후에도 공통 검색·상세 조회·실행으로 사용할 수 있습니다. 관리형 서비스는 해당 서비스 세션의 SDK 없는 도구만 지원합니다. 기존 실행 승인과 계정 사용 조건을 유지하며 미등록, 대화 불일치, 권한 제한을 구분합니다.

### 보안 입력 후 요청 자동 재개

- 일반·Instant에서 보안 카드의 ‘저장하고 이어서 진행’을 누르면 계정 연결 후 원래 요청의 남은 작업을 자동으로 이어갑니다. 필요한 승인과 결과는 같은 카드에 표시됩니다. 계정 연결만으로 인증이나 실제 작업이 성공한 것은 아닙니다. 대화 맥락이 초기화된 경우 이전 요청은 재개하지 않습니다. 다시 열 때는 상태만 확인합니다.

### 화면 글자 크기 조절

- 화면 글자 크기를 일반 설정에서 설정 → 화면 → 일반 옵션으로 옮겼습니다. 기존에 저장한 크기는 유지됩니다.
- 슬라이더를 움직일 때는 숫자만 바뀝니다. 손을 떼면 대화와 시각화 카드에 한 번만 적용되고 이 브라우저나 앱에 저장됩니다. 방향키로 조절할 때는 한 단계씩 바로 적용됩니다.

### 채팅창 카드 너비 설정

- 설정 → 화면 → 채팅창에서 ‘대화창 카드 가로 최대 크기 비율’을 40~100%로 조절합니다. 기본값은 80%입니다. 메시지 영역에 대한 비율이며 이 브라우저나 앱에 자동 저장됩니다. 기존 카드에도 즉시 반영되며 전체 화면에는 적용하지 않습니다.

### 대화에서 Instant로 돌아가기

- 일반 대화나 서비스 세션에서 뒤로 가기를 누르면 Instant로 돌아갑니다. 여러 대화를 옮겨 다녔어도 한 번이면 됩니다. Instant에서 뒤로 가기를 누르면 대화 페이지를 나갑니다. 대화 목록이나 전체 화면 카드가 열려 있으면 먼저 닫힙니다.

### 시각화 카드 크기와 전체 화면

- 시각화 카드의 너비는 채팅창 설정에 따릅니다. 높이는 내용에 맞춰 늘어나므로 카드 안에서 따로 스크롤하지 않고 대화를 내려 끝까지 볼 수 있습니다. ‘펼치기’를 누르면 같은 카드를 전체 화면에 표시합니다. 왼쪽 위 ‹ 버튼, 기기·브라우저 뒤로 가기 또는 Esc로 원래 대화에 돌아갑니다. 카드를 새로 불러오지 않아 입력값과 실행 상태를 유지합니다.

### 일반·Instant의 이전 첨부와 도구 소스 조회

- 같은 대화에서 사용자와 에이전트가 보낸 파일을 이름과 발신자로 찾고 UTF-8 본문과 ZIP 항목을 읽습니다. 답변을 작성하며 내보낸 ZIP도 바로 확인할 수 있습니다.
- 현재 채널에 연결된 라이브러리 도구의 소스와 해당 도구의 실행 규격을 직접 조회합니다. 버전과 연결 상태를 매번 확인합니다. 기존 파일 보관 기간과 도구 실행 정책은 유지합니다.

### 웹 대화 조회와 전송의 요청 한도 분리

- 같은 키로 여러 화면을 열었을 때 알림 조회가 대화 열기와 메시지 전송을 막던 문제를 수정했습니다. 알림 확인, 대화 열기, 응답 진행 조회, 이미지·첨부 조회를 각각 집계합니다. 메시지 전송과 도구 승인 한도는 유지합니다.
- 요청이 제한되면 Gateway가 다음 요청까지 남은 시간을 Retry-After로 알려 줍니다. 웹에서 대기 시간을 표시하며, 보내지 못한 메시지를 자동으로 다시 전송하지 않습니다.

## 2026-12-17 (KST)

### 일반·Instant와 서비스 문서 관리 통합

- 기본 지침, 장기기억, 일지, 사용자 정의 Markdown 파일의 조회·검색·편집·삭제와 복원을 markdown_document로 통합했습니다. 같은 요청에서 여러 문서와 링크를 함께 갱신합니다.
- 일반·Instant는 같은 키의 문서를 공유하고 서비스는 등록별로 저장합니다. 서비스의 공통 문서 접근은 원 대화가 위임한 요청과 경로로 한정합니다. Plan 중에도 별도 승인 없이 문서를 저장하며 계획 취소 뒤에도 완료된 변경은 남습니다.
- DB v52에서 기억 전용 도구 설정과 서비스별 지침·기억 토글을 정리했습니다. 조회·저장 거부, 소유자 격리, 문서 충돌 확인과 도구·계정 승인은 유지합니다.

### 도구 개발과 검증

- 일반·Instant에서 Ubuntu 연결 없이 모델이 Python과 Node.js 중 선택합니다. 새 패키지는 한 번에 확인하고 같은 키의 도구가 재사용합니다.
- 라이브러리 도구를 수정할 때 먼저 안내합니다. 이름 중복 시 교체 또는 새 이름을 선택합니다. 검증 실패 자동 수정은 기본 3회, 최대 5회입니다.
- 도구 관리에서 모의 검증, 실제 환경 검증과 실제 사용 여부를 확인합니다. 로그인 키의 기존 실행 승인과 보관함 설정은 유지합니다.

### 일반·Instant 도구와 공통 SDK

- 설정 → 도구 관리에서 최초 실행을 확인할 SDK를 선택합니다. 같은 도구의 자동 승인은 키 단위로 유지합니다. 보관함의 계정 확인은 별도입니다.
- 실제 도구는 유휴 실행 슬롯 어디서나 LAN과 인터넷을 사용할 수 있습니다. SDK를 선언하지 않은 코드도 통신할 수 있습니다. 모의 시험은 외부 통신 없이 실행합니다.
- 동일한 키의 여러 도구에서 이름별 SQLite DB를 공유할 수 있습니다. 결과 파일 6개 이상은 ZIP으로 묶습니다. 사용자 선택, 실시간 영상, 시각화 카드와 예약의 SDK 지원을 확대했습니다.
- 대화에서 SDK 자체를 개발하는 기능을 종료했습니다. 기존 Python 도구 개발과 패키지 조회는 유지합니다.

### 일반·Instant Ubuntu Runner 셸

- 연결된 Ubuntu Runner에서 일반·Instant 직접 셸 승인 절차를 제거했습니다. 계획 작성·수정·결과 정리와 지침 편집 중에도 파일 작업과 명령을 실행할 수 있습니다. 계획 취소 시 이미 실행한 변경은 유지됩니다.
- 셸 호출 형식 검사를 통합하고 DB v49에서 기존 일반 셸 승인 설정을 제거했습니다. 서비스와 일반 도구의 승인, 파일 SDK와 첨부 정책은 유지합니다.
- 대화창의 도구 승인과 외부 기억 권한 편집기에서 정상 로그인도 거부되던 오류를 수정했습니다.

### 서비스 세션 문서 v1.0

- 새 서비스와 앱 연결에 여섯 개의 Markdown 문서와 memory 폴더를 준비합니다. 설정에서 일반·Instant와 같은 파일 트리와 전체 화면 편집기를 사용합니다. 세션 재시작 시 같은 서비스의 파일을 유지합니다.
- 기존 업무 지침과 장기기억, 응답 방식, 개별 참고 자료를 보존합니다. 위임받은 요청과 원래 대화의 근거를 함께 검토하고, 변경 권한과 문서 버전을 확인합니다. 충돌은 원래 대화로 돌려보냅니다.

### Tool Runner 실시간 영상 카드

- 일반·Instant에서 도구 버전과 공개 인자를 고정한 영상 카드를 제공합니다. 도구와 계정을 확인한 뒤 한 번씩 재생합니다. 카드를 닫거나 대화를 이동하면 종료하며 재접속은 직접 선택합니다.
- RTSP 영상 도구는 보관함 계정과 PyAV·Pillow를 사용합니다. 재생 카드 전용 전송량과 실행 시간 한도를 적용하고 일반 미리보기와 기존 Ubuntu 등록 소스는 유지합니다. 에이전트 공통 지침, 개발 안내, 도구 설명과 서버 안내를 갱신했습니다.

- 모의 일반·Instant 대화에서 버전과 계정 변경, 승인 재사용과 다른 키 접근 거절, 프레임 비저장, 기존 Ubuntu 카드와 지침 병합을 시험했습니다. 가상 RTSP 카메라와 격리 러너에서 15초를 넘긴 연속 디코딩을 확인했습니다. 모바일 세로·가로와 데스크톱 브라우저에서 재생 승인·종료·다시 재생을 검사했습니다. 실제 Android WebView와 5분 전체 재생은 별도 확인이 필요합니다.

## 2026-12-16 (KST)

### 대화창 텍스트·ZIP 첨부와 러너 내부 권한

- 일반·Instant 대화창과 Runner 파일에서 대화에 첨부할 때 UTF-8 텍스트와 ZIP을 파일당 10MiB, 총 4개까지 지원합니다. 대화 전송만 56MiB로 조정하고 2MiB를 넘기기 전에 인증을 검사합니다. 큰 텍스트와 ZIP은 대화 기록에 원문을 반복하지 않고 별도 보관합니다. ZIP의 내부 경로, 암호화, 크기, 항목 수와 손상을 검사합니다.
- 일반·Instant의 general_fact_lookup으로 같은 대화에서 ZIP 목록과 UTF-8 본문 구간을 조회합니다. 바이너리 실행과 개발 서비스 원본 전달은 지원하지 않습니다. 기본·사용자 지정·빈 지침, 기존 키의 1회 병합, 토큰 교체·재시작, 실제 실행 안내와 세션 격리를 시험했습니다.
- 키 관리에 도구 러너 내부 root 설정을 추가했습니다. 신규 키는 기본 해제합니다. Ubuntu의 기존 게스트 root와 일회성 도구 컨테이너의 내부 root를 구분해 공통 지침·Terminal·개발 안내와 도구 설명에 반영했습니다. 외부 통신·보관함·실행 승인·자원 한도는 유지합니다.
- 합성 파일과 모의 모델로 10MiB 텍스트 4개, ZIP 내부 검색, 초과·손상·위험 경로 거절을 검사했습니다. 데스크톱과 Android 화면을 모사한 브라우저에서 파일 선택을 확인했습니다. 임시 Docker 컨테이너에서 root 쓰기·실행, 종료 후 초기화, 다른 키 격리와 설정 해제를 확인했습니다. 실기기 파일 선택과 실제 모델의 대용량 전체 분석은 검증하지 않았습니다.

### RTSP 사진 처리와 확장 중단 기록

- 기존 촬영 도구는 ONVIF 사진 경로에서 미지원 결과를 반환했습니다. 보관함 인증을 SDK에 맡기는 합성 요청에서 인증 제약을 재현했습니다. 과거 취소로 사라진 네 차례의 세부 원인은 확인할 수 없습니다.
- 실행 이미지에 PyAV와 Pillow를 포함하고 도구 개발 시 requests.tool_modules로 확인하도록 했습니다. SDK에 보관함 권한을 추가하지 않았습니다. 직접 통신 도구의 인증과 제한 시간, JPEG 첨부 방법을 일반·Instant 공통 지침, 개발 에이전트와 도구 설명에 반영했습니다.
- 확장 중단 코드를 리비전별로 보존합니다. 재시도·취소 뒤에도 원래 카드에 직전 사유와 횟수가 남습니다. 과거 상세 사유가 없으면 기록이 없다고 표시합니다.
- 관련 회귀 시험, 신규·기존 키 설정과 실행 안내, 재시작·토큰 교체 시 중복 방지를 검사했습니다. 외부 통신을 막은 임시 실행 환경에서 가상 계정과 합성 H.264 RTSP로 예제 도구의 JPEG 첨부를 확인했습니다. 기존 도구 설치본과 계정 권한은 바꾸지 않았고 실제 카메라와 라이브 재생은 시험하지 않았습니다.

### 도구 호출과 진단에서 누락된 ID·버전 안내

- 조회 결과가 JSON 문자열일 때 객체로 읽기 전에 ID와 버전이 누락되는 사례를 재현했습니다. 일반·Instant·관리형 서비스의 도구 설명과 실행 안내, 개발 에이전트 및 키별 공통 지침에 결과 해석과 요청 구성을 반영했습니다.
- 도구 상세 조회·호출 및 대상이 필요한 진단·관리 요청에서 필수 참조 필드가 빠지거나 잘못되면 실행 전에 거절하고 필드 이름과 수정 방법을 돌려줍니다. 원래 입력값은 반환하지 않습니다. 기존 권한과 승인, 버전 검사를 유지합니다.
- 관련 테스트 124개에서 입력 누락·자료형 오류, 올바른 호출, 버전 거절, 기존 세션 안내와 기본·사용자 지정·빈 지침 발급, 재시작·토큰 교체 시 중복 방지를 확인했습니다. 실제 모델과 카메라 동작은 시험에서 제외했습니다.

### 도구 관리 목록 기본 접기

- 도구 관리에 들어갈 때마다 하단의 Gateway 내장 도구, 스킬, MCP 그룹을 모두 접습니다. 검색하면 일치하는 그룹을 펼치고 검색어를 지우면 다시 접습니다.
- 버전 복원 직후에는 복원한 도구와 이력이 보이도록 해당 그룹을 펼칩니다. 도구의 로드 설정과 실행 권한은 그대로 유지합니다.

### 일반·Instant 지침과 기억 개편

- 새 키에서 처음 만날 때 이름·성격·호칭을 정합니다. 한 대화에서 설정을 미루거나 건너뛰고 다른 대화에서 이어갈 수 있습니다.
- 공통 행동, 첫 설정, 이름과 역할, 성격, 사용자 선호, 장기기억을 여섯 문서로 분리했습니다. 일지는 한국 날짜별로 저장하고 자동 만료하지 않습니다.
- 조건부 승인과 외부 조회 기억 권한은 일반 & Instant 대화 세션의 별도 권한 설정으로 옮겼습니다. 이전 문서의 규칙은 자동으로 가져오지 않습니다.
- 기존 개인 문서는 이전 경로에 보존합니다. 모든 키가 분리된 새 저장소를 사용합니다. 설정의 문서 편집기는 큰 원문을 분할 전송하고 동시 편집 충돌을 검사합니다.

### SDK 도구 설치 전 모의 검증

- 네트워크 등 SDK 기능을 선언한 후보를 임시로 빌드하면 격리된 환경에서 예제를 검사합니다. 통과한 경우 시험 수와 설치 절차를 안내하며 임시 실행 권한이나 설치 기록을 만들지 않습니다.
- 예상한 거절은 `ok=false`와 `reason`으로 시험합니다. 예약 필드 `error`를 사용한 예제 위치를 설치 승인 전에 한 번에 알려주며 모의 시험 실패 시 입력과 출력 원문을 제외한 위치와 원인을 제공합니다.
- 함께 사용할 수 없는 기능과 비밀값 선언 오류를 구분해 안내합니다. 기존 키와 신규 키의 공통 지침, 개발 에이전트, 도구 설명에 실제 기기 접속 방식 확인과 승인 후 설치 절차를 반영했습니다.

### 직접 통신 도구와 비밀값 보관함

- 등록 HTTPS 중계와 고정 인증 시험을 제거했습니다. 전용 Runner 한 자리에서 도구가 프로토콜을 선택합니다. 일반·Instant의 JPEG 미리보기와 첨부는 유지합니다.
- 보안 카드나 도구 관리에서 계정을 등록합니다. 암호화해 영구 보관하고 사용자가 설정에서 변경·삭제합니다. 인증 결과는 외부 서비스에 실제 요청을 보낼 때 확인합니다.
- 일반·Instant의 대상별 사용 허가, 관리형 서비스의 별도 허가, 예약별 계정 참조와 보류·재연결을 적용합니다. 직접 통신 도구와 패키지가 승인된 원문을 외부로 보낼 수 있으므로 사용 전에 확인하세요.
- 개발 규격에 합성 입력·출력 예제와 비밀값 필드를 추가했습니다. 설치 예제 오류 위치를 알려주며 기존 키와 신규 키에 공통 지침을 적용합니다.

### 일반·Instant 개인 지침 한도 확대

- 키 발급과 편집, 대화 설정, 대화 중 지침 수정에서 `AGENT.md`의 개인 지침 한도를 6,000자에서 10,000자로 늘렸습니다. 기존 문서와 공통 도구 지침의 별도 공간은 유지합니다.
- 지침 편집 도구와 모델에 문서별 한도를 안내합니다. `INSTANT.md` 등 다른 지침 문서는 기존 6,000자를 유지합니다.
- 관련 테스트 71개에서 저장 한도, 기본·사용자 지정·빈 지침 발급, 재시작과 토큰 교체, 일반·Instant 모델 입력 구성을 확인했습니다. 키 편집 화면은 Chromium의 모바일 세로·가로와 데스크톱에서 검증했습니다. 실제 모델 호출과 Android 실기기 검증은 제외했습니다.

### 일반 대화와 Instant의 설치 도구 공유

- 마루이가 일반 대화 또는 Instant에서 설치·자동 등록한 라이브러리 도구는 같은 키의 두 채널에서 필요할 때 검색해 사용할 수 있습니다. 이전에 한 채널에만 자동 연결됐던 기본 설정도 보완합니다. 사용자가 저장한 연결·로드·실행 승인 설정은 유지합니다.
- 서비스 전용 설치, 임시·세션 범위, 수동으로 가져온 스킬은 기존 정책을 따릅니다. 도구 버전은 공유하며 복원 승인 시 영향받는 채널을 표시합니다. 설치 기록은 요청 출처로 표시합니다.

### 전용 실행기의 직접 통신

- gateway.network를 선언한 도구와 승인된 direct SDK는 전용 한 자리의 별도 bridge에서 외부와 LAN으로 연결합니다. 통신 자체에는 관리자 첫 승인이 없으며 목적지·프로토콜별 제한을 두지 않습니다. 등록 HTTPS 중계와 비밀값 처리는 분리했습니다.
- 새 direct SDK의 관리자 배포 팝업에서 요청 키의 일반·Instant 도구 실행 기본값을 자동·조건부·수동으로 정합니다. 직접 통신 도구의 권한과 위험을 실행 카드 및 설정에 표시합니다. [설계와 검증](docs/TOOL_RUNNER_NETWORK_DESIGN.md)을 참조하세요.

### 배포 이미지 보관 정책

- 배포 후 서비스별로 latest와 직전 버전을 유지하도록 호스트 정리 도구와 배포 지침을 추가했습니다. Gateway 48개 및 Runner Controller 8개 버전을 각각 2개로 줄였습니다. 현재 직전 복구 태그는 두 서비스 모두 before-execution-approval-q4niyy입니다. 이전 작업 기록의 오래된 로컬 태그는 제거됐습니다.

### 격리 도구 실행 승인

- 일반·Instant의 검증된 도구에 자동·조건부·수동 설정을 연결했습니다. 승인 카드에서 이번 요청에 한해 허용하거나 모드를 선택할 수 있습니다. 도구 관리에서 키 기본값과 버전별 예외를 조정합니다.
- 외부 작업 승인은 분리하고 같은 요청의 동일한 GET 조회는 별도 동의를 받아 재사용합니다. 일반 API 요청과 승인 응답의 분당 한도를 분리했습니다.

### SDK 라이브러리와 네트워크 전용 실행

- 일반·개발 4자리와 네트워크 전용 1자리를 분리했습니다. 승인한 HTTPS 연결로만 요청을 보내고 등록된 미디어를 첨부하거나 MJPEG 미리보기를 표시합니다.
- 공통 SDK 버전, 키별 허가, 패키지 검토와 환경 용량을 관리합니다. 배포 시 검토한 의존성을 재확인하고 설치 재개 시 원래 요청과 권한을 다시 검사합니다.
- 자동 재개한 도구는 설치 전에 SDK의 모든 합성 예제와 대조합니다. 불일치한 예제 번호와 실패 사유를 개발 모델에 전달합니다.
- 기존 키와 새 키에 공통 사용 지침을 추가합니다. 기존 사용자 지침은 유지합니다.

### 기존 키와 신규 키에 공통 도구 개발 지침 적용

- 일반·Instant의 AGENT.md에 공통 도구 개발 지침을 한 번씩 추가합니다. 키 발급 시 개인 지침을 지정하거나 비워 둔 경우도 포함합니다. 개인 문구와 장기기억은 보존하며 같은 업데이트를 재적용하지 않습니다.

### 도구와 SDK 확장 요청 기준

- 기기별 동작은 도구로 구현하고 공통 기능의 재사용 가능성을 먼저 검토하도록 기본 지침, 실행 시 안내, 개발 에이전트와 도구 설명을 맞췄습니다. 기존 사용자 지침과 승인 권한은 유지합니다.

### 격리된 SDK 개발과 배포 후 재개

- 기존 다섯 실행 자리 중 한 자리만 개발에 허용합니다. Codex가 작성한 SDK 모듈을 외부 연결 없이 합성 시험하고 승인된 모듈만 별도 실행기에서 등록합니다.
- 원본 삭제와 개발 도구 권한 철회를 다시 확인합니다. 실패·복구 뒤에는 같은 카드에서 사용자가 다시 개발을 승인할 수 있습니다.
- 등록 후 검증에 실패하면 추가한 모듈을 해제합니다. 결과 불명 시 후속 배포를 중지합니다. 정상 등록 후 원래 대화에서 한 번만 도구 설치를 제안합니다.

### 확장 요청 카드와 관리자 단건 인증

- 원래 요청의 카드에 개발 승인과 취소, 진행 상태를 표시합니다. Instant 이동 알림에는 변경 내용이나 서비스 결과를 싣지 않습니다.
- 검증된 변경본의 배포 결정은 전용 창에서만 인증하고, 권한과 변경본이 달라지면 처리를 중단합니다.

### Gateway 확장 후 도구 설치 재개

- 일반 대화, Instant, 서비스에서 검토·배포된 기능으로 설치를 재개할 때 원래 요청과 설치 결과를 연결합니다. 도구 자동 등록 설정을 꺼도 사용자가 승인한 설치를 진행할 수 있습니다.
- 동일한 요청과 후보를 다시 제출하면 이전 결정을 확인합니다. 사용자 승인 없이 거절된 설치를 반복하지 않습니다.

### 장기기억 항목 수정 및 삭제

- 일반 대화와 Instant에서 장기기억 한 항목만 수정하거나 삭제할 수 있습니다. 원문과 변경 내용을 확인해 승인하면 해당 항목에만 반영합니다. 파일 전체 삭제와 구분해 표시합니다.
- 장기기억 주제를 일반 Markdown 편집 도구에 전달하면 전용 도구를 안내합니다. 기존 대화의 도구 목록과 기본 지침, 계획 및 실행 지침도 갱신했습니다.

### 도구 관리, 추론, 예약 및 최적화

- 대화에서 도구 이력과 사용량을 조회하고 승인 후 설정 변경, 비활성화, 복원, 가져오기·내보내기, 최적화를 요청할 수 있습니다.
- 일반·Instant에서도 단건 승인을 거쳐 제한된 AI 추론을 실행합니다. 직접 예약은 실행 환경 확인, 첨부 검증과 상태 읽기를 지원합니다. 상태 조회 결과는 원래 대화에만 전달합니다.
- 최적화 후 선택적으로 격리 검증을 시작하고 도구 관리에서 암호화 상태 데이터의 용량을 확인할 수 있습니다.

### 도구 상태, 파일과 카드

- 도구 상태를 세션·도구 범위로 구분하고 리비전 충돌을 검사합니다. 일반·Instant에서 파일과 카드 게시 기능을 단건 승인으로 사용할 수 있습니다.

### 도구 인증과 API 호출

- 인증정보의 일회성 사용과 선택적 암호화 저장을 구분합니다. 외부 API는 고정 주소와 명시적 승인, 제한된 공개 응답 필드를 사용합니다.

### 도구 검증 및 진단

- 설정에서 전체 또는 개별 검증을 실행하고 버전별 점검 시각과 사유를 확인할 수 있습니다. 등록 규격 확인과 격리 검증 결과를 구분합니다. 에이전트는 연결된 도구의 진단 결과를 조회할 수 있습니다.

### 도구 탐색과 개발, 보안 입력 및 장기기억 관리

- Gateway 내장 도구 목록에 검색·상세 조회·호출·개발 및 설치를 표시합니다. 설치 제안 조회와 1회 승인 후 제출, 중복 방지와 거부 이력을 추가하고 정상적인 동적 도구 호출이 오류로 처리되던 경로를 수정했습니다.
- 직접 로드한 도구와 필요시 사용하는 도구를 함께 찾고 규격·검증 상태·권한을 확인할 수 있습니다. 대화별 제공 기능에 맞춰 도구 개발과 실행 지침을 보완했습니다.
- 등록한 독립 도구의 버전을 시각화 카드에 연결할 수 있습니다. 일반·Instant용 SDK와 Gateway 확장 요청, 관리자 검토와 검증 재개를 추가했습니다.
- 키 관리에서 승인한 HTTPS 주소에 1회용 보안 입력으로 인증 확인을 요청할 수 있습니다. 비밀값은 모델에 전달하지 않습니다.
- 일반·Instant의 장기기억 주제 파일은 현재 내용을 확인하고 별도로 승인한 후 삭제할 수 있습니다.

### 도구 결과 파일 용도 표시

- 도구가 첨부 파일마다 용도를 제안하면 직접 실행과 예약 결과에서 파일 이름 옆에 표시합니다. 용도만으로 파일을 삭제하거나 보관 기간을 바꾸지 않습니다.

## 2026-12-15 (KST)

### 도구 최적화와 사용 통계

- 설정 → 도구 관리에서 주간 최적화와 지금 최적화를 지원합니다. 정기 실행은 매주 일요일 오전 4시이며 기본으로 꺼져 있습니다.
- 채널별 성공 요청 수와 사용 일수를 집계합니다. 직접 지정과 제외 설정을 유지하고, 미사용 도구와 중복 도구는 검토 목록에 표시합니다.
- 미사용 가상환경 정리와 휴지통 자동 비우기는 각각 선택할 수 있습니다. 두 옵션 모두 기본 해제입니다. Instant에서 회차 결과와 영구 도구 등록·삭제 알림을 볼 수 있습니다.

### 도구 직접 실행 예약

- 예약 관리에서 연결한 독립 스크립트와 JSON 입력, Runner 파일, 승인 방식과 결과 수신처를 지정할 수 있습니다. 기존 예약의 수신처는 유지합니다.
- 매번 승인, 등록값으로 자동 실행, 범위를 벗어날 때만 승인 중 선택합니다. 승인 기한은 기본 24시간이며 다음 회차가 먼저 오면 이전 요청은 만료됩니다.
- 대화에서 승인한 결과는 같은 대화로 받을 때 한 카드에서 갱신됩니다. 실행 기록에서 실제 버전과 전달 상태를 확인하고, 전달 실패 시 저장된 결과만 다시 보낼 수 있습니다.

### Runner 파일 탐색기와 도구 공유

- 실행 환경 및 저장공간에서 파일을 편집하고, 복사·이동·압축·복원하거나 대화 초안과 도구 실행 입력에 전달할 수 있습니다. 파일 관리 권한은 키 관리에서 따로 설정합니다.
- 공유 도구는 관리자가 검토한 버전만 가져올 수 있습니다. 세션 전용 도구와 여러 워커의 최초 검증 잠금을 추가했습니다. 서비스 SDK 도구는 등록 전 승인과 모의 검증을 거칩니다.
- Android 2.12에서 스킬 폴더의 바이너리 보존과 Runner 다운로드를 지원합니다.

### AI 도구 개발과 스킬 교환

일반·Instant·관리형 서비스에서 모델이 독립 Python 도구를 작성하고 합성 입력으로 검증한 뒤 같은 요청에서 사용할 수 있습니다. 범용 도구 자동 등록과 자동 수정 횟수를 설정할 수 있습니다. 재현된 코드 결함은 이전 정상 버전 또는 검증한 수정본으로 복구하며, 사용자 코드의 변경에는 별도 승인이 필요합니다.

스킬 ZIP·웹 폴더에서 YAML과 바이너리 자산을 검사하고 새 스크립트는 첫 실행 전에 검증합니다. 스킬 전체 또는 단독 도구를 SKILL.md 기반 ZIP으로 내보낼 수 있습니다. 실행 검증에 실패하면 실제 사용자 요청을 시작하지 않습니다.

### 도구별 로드 설정과 격리 실행

설정 → 도구 관리에서 도구를 검색해 여러 항목의 기본값을 함께 바꾸고, 대화별 설정·서비스 연결·사용량·실행 제한 시간을 관리할 수 있습니다. 일반·Instant에서 연결한 독립 스크립트를 직접 실행하고 같은 카드에서 결과와 첨부 파일을 확인하거나 취소할 수 있습니다.

등록 스크립트는 실행마다 별도 컨테이너를 사용합니다. 서버 전체에서 동시에 5개까지 실행하고 나머지는 대기합니다. 승인한 패키지의 가상환경은 같은 키 안에서 재사용합니다. 실행 환경 용량과 Ubuntu Runner의 폴더·프로젝트를 읽기 전용으로 조회할 수 있습니다.

### 스킬 도구 버전 이력과 직접 복원

설정 → 도구 관리에서 스킬의 도구를 열면 버전 이력과 현재 버전에서 달라진 파일을 볼 수 있습니다. 복원 전에 대상 파일과 연결된 서비스를 표시합니다. 다른 도구의 공유 파일이나 요청 권한이 달라지는 경우에는 복원을 차단합니다. 이전 버전은 이력에 남으며 복원만으로 도구가 실행되지는 않습니다.

### 도구 목록과 장기기억 검색 설정

대화 설정에 도구 관리 화면을 추가했습니다. 현재 키의 내장 도구와 스킬 실행 항목을 검색하고 서비스별 호출 이름과 연결 상태를 확인할 수 있습니다. Codex의 장기기억 검색은 키 공통 설정 또는 일반·Instant별로 항상 로드, 필요시 사용, 비활성화 중에서 선택합니다. 기존 스킬의 실행 방식은 그대로 유지합니다.

### 일반·Instant 대화의 자동 기억 선별

한 발언 안에 섞인 일시적인 경험과 평소 취향을 구분하도록 지침을 다듬었습니다. 이번 요청에서 확인한 기억은 다시 읽는 절차를 줄이고, “이번만”과 “이번에만”으로 한정한 말은 후속 대화에서도 일반 장기기억 저장 근거에서 제외합니다. 계획의 필수 기억 저장 단계에서 실제 저장이나 기존 항목 확인이 없으면 실패로 표시하고 의존 작업을 중단합니다.

### 새 Gateway 키의 대화 지침과 장기기억

서비스 연결 전에도 키를 발급하면 일반 대화와 Instant에 필요한 기본 문서와 작업 절차·시각화 카드 기억을 바로 준비합니다. 프로필은 비어 있으며, 발급할 때 입력한 지침은 AGENT.md에 그대로 사용합니다. 기존 키의 문서와 기억은 유지합니다.

### 일반·Instant 대화의 기억 정정과 문서 읽기

모델이 미리 선택해 읽은 장기기억도 바로 정정할 수 있습니다. 대상이 여러 개이거나 새 값이 다른 파일에 있거나 편집 중 내용이 바뀌면 기존 항목을 유지합니다. 계획 단계에서 저장한 결과도 원래 대화와 기록에서 확인할 수 있습니다. 긴 파일을 함께 읽을 때는 항목 단위로 분량을 나눕니다. Instant와 예약 전용 지침의 중복을 줄이고 서비스 캐시는 모델이 고른 결과만 대화에 전달합니다.

### 서비스 지침과 장기기억의 충돌 질문

일반·Instant 대화에서 서로 다른 결정을 한 항목씩 묻습니다. 추가 의견은 해당 조항에 반영하고 다른 본문은 유지합니다. 처리 오류와 시간 초과를 구분해 알리고, 입력했던 답변으로 다시 시도할 수 있습니다. 모든 항목에 답하면 선택 내용과 저장 결과를 확인할 수 있습니다.

### 입력창 위 첨부 파일 목록

첨부한 파일은 입력창 위에 클립 아이콘과 함께 한 줄씩 쌓입니다. 파일이 4개면 첫 파일명과 `+3`만 표시합니다. `+3`을 눌러 전체 목록을 펼치고 파일명 옆의 ×를 눌러 개별 파일을 뺄 수 있습니다.

## 2026-12-14 (KST)

### 서비스 업무 지침과 장기기억 변경

일반·Instant에서 이전 대화의 첨부 문서와 개정본을 선택해 서비스 지침에 반영할 수 있습니다. 관리형 서비스와 앱 연결형 서비스 모두 자신의 지침과 장기기억을 조회하고 변경을 제안할 수 있습니다. 충돌하면 원래 대화에서 선택지와 추가 의견을 받고, 권한과 리비전을 다시 검사합니다. 저장 후에는 실제 리비전을 표시합니다. 업무 지침 한도를 32,000자로 늘렸습니다.

### Ubuntu Gateway 격리 오류 수정

Ubuntu 24.04에서 Docker의 기본 AppArmor 정책으로 인해 Bubblewrap 실행이 거부되던 문제를 수정했습니다. 설치 시 Gateway 전용 정책을 연결하고 시작 후 첫 상태 검사에서 실제 샌드박스를 검증합니다. 기존 서버는 작업이 끝난 뒤 서버 폴더에서 `python3 scripts/gateway_apparmor.py --apply`를 실행하세요. 러너 설정과 데이터 볼륨을 유지합니다.

### 개발 에이전트와 키별 Runner RAM

일반 대화와 Instant는 간단한 작업을 직접 실행하고 복잡한 개발은 개발 에이전트에 위임할 수 있습니다. 필요한 대화 인용과 첨부 파일을 선별하고 원래 대화에서 결과와 승인 요청을 확인합니다. 기존 터미널 서비스의 기본 표시 이름을 변경하며 서비스 ID와 편집한 지침은 유지합니다.

키 관리에서 실행 RAM을 1·2·4·8·16 GiB 중 선택합니다. 기존 키는 1 GiB로 시작합니다. 영구 저장공간은 유지되며 실행 중인 작업이 있으면 한도 축소를 보류합니다.

### Ubuntu 설치 안내

웹 안내의 서버 설치 메뉴에서 Docker 준비부터 GitHub 복제, Codex 로그인, 키 발급까지 확인할 수 있습니다. HTTPS 또는 HTTP를 선택하고 러너 포함 여부를 바꾸면 설치 명령과 접속 주소가 함께 바뀝니다.

### Gateway HTTP 직접 접속

새 설치에서 `./setup.sh --http`를 선택하면 Caddy 없이 로컬 8000번 포트로 접속합니다. 기본 설치는 HTTPS를 유지합니다. HTTP에서는 로그인 정보와 대화가 평문으로 전송됩니다.

### Gateway 키별 스킬 저장과 Ubuntu 설치

스킬 지침과 첨부 파일을 각 키의 SQLite 레코드로 이전합니다. 기존 스킬의 파일 내용과 리비전은 유지됩니다. macOS와 Ubuntu에서 `./setup.sh`로 새 설치용 설정을 준비할 수 있습니다.

### 개인 스킬 분리

개인 가계부 패키지 없이 Gateway를 시작할 수 있습니다. 지출 카드의 결제수단은 각 키에 연결된 스킬에서 불러옵니다.

### 저장소 배포 설정 분리

개인 가계부 문서와 서버별 설정을 Git에서 제외하고 로컬 접속용 Compose와 Caddy 설정 예시를 추가했습니다.

### 시각화 카드 첨부 파일 펼치기

시각화 카드 아래의 ‘첨부 파일’을 누르면 원본 파일 목록이 펼쳐집니다. 파일 이름을 눌러 내려받거나 ‘첨부 파일’을 다시 눌러 목록을 접을 수 있습니다. 목록을 열고 닫아도 카드에 입력한 내용은 유지됩니다. 미리보기가 없는 답변의 파일은 바로 표시됩니다.

### 시각화 카드 테마와 입력란 줄바꿈

시각화 카드의 기본 화면과 입력란이 채팅 테마와 글자 크기 변경을 바로 반영합니다. 카드 폭이 좁아지면 문서 선택란과 거래일 등 각 입력란이 제목과 함께 다음 줄로 이동합니다. 그래프나 그림에 직접 지정한 색상은 유지됩니다.

### 시각화 카드에서 실행하고 결과 갱신하기

시각화 카드 안에서 입력, 실행, 결과 확인을 이어갈 수 있습니다. 공동생활비 카드에서 날짜와 결제수단, 분류, 금액, 항목을 입력하고 ‘업로드 내용 확인’을 누르세요. 초안과 문서를 검토한 뒤 ‘확인하고 저장’을 누르면 가계부 스킬이 시트에 기록하고 재조회합니다. ‘수정’으로 돌아가거나 ‘새로고침’으로 회계월 합계와 최근 등록 내역을 확인할 수 있습니다. 응답이 끊기면 같은 카드에서 저장 여부를 먼저 확인하세요. 활성 대화를 다시 열면 확인 대기 중인 초안이나 마지막 저장 결과를 불러옵니다.

### 사진 미리보기

실행 카드 형식에 오류가 있으면 채팅에 안내가 표시됩니다. 함께 첨부한 index.html 또는 하나뿐인 HTML 페이지는 화면 미리보기로 열립니다. 실제 실행은 정상 등록된 카드에서 가능합니다. 답변 사진을 열면 오른쪽 위에 저장, 공유, 닫기 아이콘이 순서대로 표시됩니다. 답변에 파일로 첨부된 사진도 그림을 누르면 전체화면에서 원본을 저장하거나 공유할 수 있습니다. Android에서 첨부 사진 공유는 앱 2.11부터 지원합니다.

### 답변 안에서 작업 실행과 라이브 영상 보기

일반 대화에서 계획을 다시 요청하면 같은 대화의 최근 사용자 요구사항을 인용할 수 있습니다. 대화목록을 연 상태에서 뒤로가기를 누르면 목록만 닫히고 현재 대화가 유지됩니다. Plan의 일반 대화 단계에서 만든 실시간 보기 카드는 최종 답변에서도 열 수 있습니다. MP4 첨부는 대화 안에서 바로 재생할 수 있습니다. PNG·GIF는 원본으로 표시하고 HEIC·HEIF는 JPEG, MOV·MKV는 MP4 미리보기를 만들어 표시합니다. 첨부 링크에서는 원본을 받을 수 있습니다. 유튜브 영상 링크 아래의 채팅에서 재생을 누르면 공식 플레이어가 열립니다. Android 앱에서는 2.9부터 지원합니다. 서버 재시작으로 중단된 Plan 요약은 완료된 단계의 결과로 이어집니다. 표시할 HTML이 없는 카드에는 실행 및 실시간 보기 컨트롤만 표시됩니다. 실행형 미리보기에서 **실행 및 실시간 보기**를 열고 값을 입력한 뒤 버튼을 누르면 해당 답변에 저장된 Python 작업이 키 전용 Ubuntu runner에서 실행됩니다. 일반·Instant 대화의 runner 연결이 필요합니다. 실시간 영상은 소리를 제외한 최대 초당 5프레임으로 표시되며 영상 닫기 또는 대화 이동으로 종료됩니다.

### Ubuntu 러너 파일 첨부

일반·Instant·서비스 대화에서 러너 파일을 직접 첨부할 수 있습니다. 이미 생성된 파일은 다시 생성할 필요가 없습니다.

### 이전 공용 실행기 정리

HTTP 스킬 실행기와 작업별 빌드 컨테이너의 서버 코드를 제거했습니다. 기존 서비스 작업의 실행 기록은 대화에서 계속 조회할 수 있습니다.

### 키 전용 Ubuntu 러너의 대화 연결

일반·Instant·개별 서비스 설정에서 키 전용 러너를 연결할 수 있습니다. 일반 대화 도중 연결을 바꾸면 같은 대화의 다음 요청부터 변경된 도구를 사용합니다.

### 키 전용 SSH runner 저장공간과 네트워크

시험 컨트롤러는 키별 ext4 디스크와 격리 네트워크를 생성합니다. 작업 파일과 패키지를 같은 디스크에 저장하고 키 설정에 따라 인터넷 및 LAN 접속을 전환합니다.

### Ubuntu 러너 작업 디스크와 pip 설치

Ubuntu 러너는 작업당 512 MiB 디스크를 사용합니다. Bash 요청에 pip_install 배열을 지정하면 전용 가상환경에 패키지를 설치합니다. 빈 배열은 pip만 준비합니다. 같은 호출에서 .venv/bin/python으로 실행하세요. 설치 단계의 파일당 제한을 해제하며 일반 명령의 파일당 제한은 1 MiB입니다.

### 서비스 스킬 파일 열람

서비스 세션은 연결된 스킬의 전체 파일 목록을 받고, 필요한 텍스트 파일을 상대 경로로 읽습니다. keys/ 파일도 읽을 수 있으며 읽은 내용은 서비스 모델에 전달됩니다. 접근 여부만 확인할 때는 service_skill_read_file의 verify_only 옵션으로 파일 본문 없이 읽기 가능 여부와 비어 있는지만 확인합니다.

### 연결형 서비스의 대화 중 문서 갱신

일반·Instant 대화에서 마루이홈 같은 연결형 서비스의 전용 장기기억과 업무 지침을 갱신할 수 있습니다. 서비스 설정에서 대화로 변경할 항목을 선택하세요. 기본값은 장기기억 허용, 업무 지침 해제입니다.

### 화면에 맞는 미리보기 너비

대화 목록이 전체 화면으로 열릴 때는 미리보기가 본문 너비를 채웁니다. 목록이 부분 패널로 열릴 때는 모델이 선택한 작은 폭·보통 폭·넓은 폭을 적용합니다. 너비 지정이 없는 기존 미리보기는 보통 폭으로 표시합니다.

### 대화 블록 복사

설정 → 테마에서 라이트 13종과 다크 7종을 선택할 수 있습니다. 기본값인 시스템 설정은 라이트 모드에서 모노 스톤, 다크 모드에서 로즈우드 엠버를 적용합니다. 직접 선택한 테마는 다음 실행에도 유지됩니다. 모든 테마에서 AI 답변은 대화 배경 위에 바로 표시됩니다.

대화의 프롬프트·코드·Markdown 블록은 오른쪽 위 **복사하기**를 눌러 해당 블록의 내용만 복사합니다.

### 대화 속 미리보기와 미디어 재생

일반·Instant 대화에서는 직접 눌러보는 화면이나 생성된 음성·영상을 답변 안에서 열 수 있습니다. 시간이 오래 걸리는 작업은 제안된 범위를 선택한 뒤 진행합니다. 파일 이름을 누르면 내려받을 수 있습니다. 대화형 화면은 내용에 맞춰 높이가 바뀌며, 차트 아래의 범례와 상세 정보까지 대화창을 스크롤해 볼 수 있습니다.

### 대화 답변의 목록 형식

일반 대화와 Instant는 한 주제 안의 독립 항목을 불렛으로 나누고, 순서가 중요한 절차에는 번호를 사용합니다. 하나로 이어지는 인과 설명은 짧은 문단으로 작성하며 사용자가 요청한 형식을 우선합니다.

### 서비스별 주제 기억

서비스에 계속 적용할 답변 형식이나 말투를 알려주면 모델이 해당 서비스의 RESPONSE_STYLE.md에 기록합니다. 같은 주제의 파일이 있으면 기존 파일을 갱신하고, 다른 주제에는 필요한 파일을 새로 만듭니다. 서비스 설정에서 대화로 장기기억 변경을 켜야 합니다.

### 대화에서 선택하여 답하기

모델이 선택형 질문을 하면 항목을 고르고 오른쪽 아래의 **답변 보내기** 텍스트를 누릅니다. 마지막 **추가 의견** 칸에는 선택에 붙일 조건을 쓰거나 의견만 입력할 수 있습니다. 열린 질문에는 기존 대화 입력창으로 답합니다. 웹과 MaruiAndroid 앱에서 같은 방식으로 사용합니다.

### 터미널 프로젝트 찾기와 전환

일반 대화에서 “내가 만든 프로젝트 보여줘”라고 하면 같은 키의 터미널 프로젝트를 최근 작업순으로 확인할 수 있습니다. “윤년 계산기 코드 보여줘”는 현재 대화의 작업 대상을 유지하고, “윤년 계산기 이어서 작업하자”는 이 대화의 작업 대상을 전환합니다. 이름이 비슷한 프로젝트가 여럿이면 대상을 확인합니다.

### 대화에서 서비스 자동 승인 설정

서비스 설정에서 Ubuntu 러너 영역과 사용 스킬 사이에 구분선을 추가했습니다.

러너 승인 요청에서 ‘이 서비스에서 자동 승인’을 선택해 파일 수정·셸 실행의 기본값을 함께 변경할 수 있습니다.

### 서비스별 Ubuntu 러너 승인

Ubuntu 러너 연결 아래에서 임시 작업 폴더 파일 수정과 셸 실행의 승인 방식을 각각 선택할 수 있습니다.

### 일반 대화에서 서비스 지침과 장기기억 관리

일반 대화에서 모델이 사용자 발언의 적용 범위를 판단합니다. Gateway는 같은 키의 서비스별 변경 권한과 문서 버전을 검사하고, 반영한 위치를 대화에 표시합니다.

### 키별 스킬 파일 저장

스킬 목록 옆 +를 누르면 설정 메뉴와 같은 세로 목록에서 새 스킬 작성 또는 파일에서 가져오기를 선택합니다. ZIP 파일 선택과 폴더 선택도 같은 형식으로 표시합니다. 스킬 추가 팝업을 열 때 터치 강조 테두리를 제거하고 키보드로 선택한 목록 항목은 밑줄로 표시합니다. 기존 스킬을 키별 파일 패키지로 이전합니다. 새 키에는 Terminal을 제공합니다. 마루이 앱 전달은 별도 스킬 설치 없이 연결된 서비스를 사용합니다.

### Ubuntu runner 네트워크

Ubuntu runner 컨테이너는 전용 Docker 브리지를 통해 맥의 LAN과 인터넷에 접속합니다. 컨테이너에서 `ping -c 2 192.0.2.1`로 LAN 경로를 확인할 수 있습니다. 스킬 스크립트에는 기존 샌드박스 정책이 적용됩니다.

러너에서 답변에 첨부한 JPEG 사진은 원래 채팅에 미리보기와 다운로드 링크로 표시됩니다.

### 대화 설정과 장기기억

- 기본 모델 설정의 추론 강도는 슬라이더에서 확인하도록 중복 값 표시를 제거했습니다.

- 일반 설정의 ‘기본 모델’에서 일반 대화와 Instant 대화의 모델과 추론 강도를 각각 설정합니다. 각 대화 제목 옆 물음표에서 두 설정의 설명을 함께 볼 수 있습니다.

- 설정 목록으로 돌아올 때 항목 위아래에 포커스 선이 남던 현상을 수정했습니다. 키보드 포커스는 항목 이름 아래에 표시합니다.

- 설정 도움말의 원형 물음표를 제목 글자 높이에 맞추고, 터치 영역은 유지하면서 아이콘 크기를 줄였습니다.

- 스킬 파일·예약 본문의 전체 화면 편집, 설정 도움말과 모바일 예약 레이아웃을 개선했습니다.

- 일반·Instant·서비스 세션과 예약 설정 제목 옆 물음표에서 항목별 설명을 볼 수 있습니다.

- AI 자율 발화 지침을 Markdown으로 표시하고 전체 화면에서 별도로 편집·저장하도록 변경했습니다.

- 일반 대화와 예약 판단에서 모델이 필요한 기억 주제를 고른 뒤 본문을 읽습니다. 예약에 저장된 정보가 필요하면 모델이 추가로 판단합니다.

- 알림 및 실행 화면의 ‘대화에서 예약 관리 허용’ 아래에 설정 효과와 기존 예약 유지 여부를 안내합니다.

### 서버와 Android 앱 경로 정리

- 서버를 `~/Desktop/LLMServer/server`로 이동하고 공용 인증서 경로와 Android 앱 문서 링크를 갱신했습니다. Compose 프로젝트명은 `llm-gateway`를 유지합니다.

- Android 채팅 앱을 `~/Desktop/LLMServer/MaruiAndroid/`로 옮기고 구형 테스트 앱을 제거했습니다.

### 스마트홈 루틴과 서비스 예약

- 마루이 홈의 루틴 조회·변경·삭제, 특정 회차 건너뛰기와 실행 기록 조회를 연결된 앱으로 전달합니다. “기상 루틴에서 주말 실행만 꺼 줘”처럼 루틴과 변경 범위를 지정하세요. 여러 기기를 같은 시간에 작동시키려면 한 요청으로 보내세요. 지원하는 마루이 앱 버전이 필요합니다.

- 자연어로 요청한 스마트홈 기기 제어 예약은 시간 표현을 그대로 마루이 앱에 즉시 전달합니다. 앱이 예약하고 실행하며, 연결 실패 시 서버 예약을 만들지 않습니다. 일반 알림, 상태 조회, AI 작업과 다른 서비스 예약은 기존 방식을 유지합니다.

- 일반 대화와 Instant에서 마루이 등 연결된 서비스의 작업을 예약할 수 있습니다. 등록 답변에 서비스 이름을 표시합니다.
- 예약 실행 시 연결과 권한을 다시 확인하고 앱이 회신한 처리 결과를 실행 기록과 알림에 반영합니다. 전달 후에는 응답이 없어도 명령을 자동으로 다시 보내지 않습니다.

## 2026-12-13 (KST)

- 일반 대화 요청이 계획으로 나뉘어도 원래 요청에 근거해 장기기억을 저장합니다. 저장이 거부되거나 파일 쓰기에 실패하면 해당 단계를 실패로 표시하고 후속 의존 작업을 중단합니다.

- 모바일에서 Brave API 키를 입력할 때 키보드 위에 입력칸과 키 저장 버튼이 보이도록 설정 창 높이와 스크롤 위치를 조정합니다.

- 지정된 웹 서치 소유자는 스킬 관리의 keys/brave-key.log에서 서버 공용 Brave 키를 등록·교체·삭제할 수 있습니다. 키 원문은 다시 표시하지 않습니다.

- 웹 서치가 Brave API를 먼저 사용하고 키 누락이나 장애 시 Bing RSS로 전환합니다. 답변에 사용한 검색 경로를 표시합니다. 검색 상한은 web-search 스킬 또는 서비스 지침에서 편집할 수 있습니다.

- 일반 대화·서비스·Plan에 공통 진행 보고 도구를 연결했습니다. 원래 대화의 실행 중 영역에서 최신 보고를 두 줄까지 표시하고, 종료 후에는 한 줄 요약과 최종 답변을 남깁니다. 재연결은 복구까지, 복사 알림은 3초 동안 입력창 위에 표시됩니다.
- 맨 아래에서 읽고 있으면 답변과 진행 내용이 늘어날 때 자동으로 하단을 유지합니다. 위로 스크롤하면 멈추고 맨 아래로 돌아가면 다시 따라갑니다.

- 터미널 프로젝트 승인 카드에 작업 목적, 관련 파일, 수행할 동작과 예상 변경 사항을 한국어로 표시합니다. Gateway가 파일 변경 여부를 별도로 표시하며 실제 명령어는 펼쳐서 확인할 수 있습니다.

- Plan 모드의 답변 아래에 있는 세 버튼의 테두리를 없애고 **계획대로 실행**만 테마 강조색과 굵은 글씨로 표시했습니다.

- 대화 목록에서 고정된 세션, 일반 세션, 태그, 서비스 세션 제목을 조금 키우고 더 굵게 표시해 목록 항목과 구분했습니다.

- 웹 대화에서 내가 보낸 말풍선의 날짜·시각 오른쪽에 있는 복사 아이콘을 누르면 본문만 바로 복사됩니다. 줄바꿈과 마크다운은 유지되고 작성자, 시각, 첨부 목록은 제외됩니다.

- 대화 삭제 확인창의 취소·삭제 버튼에서 검은 테두리를 없애고 키보드 포커스를 밑줄로 표시합니다.

- 웹 대화 설정과 예약·서비스 편집 창에서 직접 수정할 수 있는 텍스트, 숫자, 시간 값을 가운데 정렬했습니다.

### 대화 요청에 따른 모델 판단

- Instant 맥락 초기화 의도와 복합 요청의 분할 및 실행 순서를 모델이 판단합니다.
- 일반 대화 지침이 비어 있어도 모델이 권한이 있는 서비스의 설명과 기능을 참고해 연결 여부를 결정합니다.
- 주제별 장기기억 미리보기와 서비스 조회 기록을 바탕으로 관련 문서와 재사용할 결과를 선택합니다. 실행 계획에서 조회 결과의 보관 기간도 지정합니다.
- 자율 발화에 기억과 최근 대화 설정을 각각 반영하고 기존 시간·횟수 제한을 유지합니다.

### 대화에서 문서와 장기기억 관리

- 일반 대화와 Instant에서 모델이 현재 요청, 같은 키의 기본 Markdown 문서 다섯 개와 주제 색인을 보고 저장 여부와 위치를 결정합니다. 별도의 자동 저장 허용 문구가 없어도 동작합니다.
- 대화에서 `INSTANT.md`와 `SCHEDULE.md`를 직접 수정하거나 관련 선호를 알려줄 수 있습니다. 자동으로 변경된 기본 문서의 이름을 답변 아래에 표시합니다.
- 사용자의 저장 거부, 키와 서비스 간 격리, 원문 근거 확인, 권한 설정 보호, 동시 수정 충돌 검사를 적용합니다.

### 모바일 화면

- 터치 기기에서 대화 입력창, 문서 편집기, 키 관리 입력란을 누를 때 화면이 자동으로 확대되는 현상을 줄이기 위해 입력 글자 크기를 최소 16px로 유지합니다.
- 웹 대화, 키 관리, 안내 및 업데이트 화면에서 두 손가락 확대를 제한했습니다. 웹 대화의 글자 크기는 설정 → 일반 설정에서 조절할 수 있습니다.

- 일반·Instant 및 서비스 장기기억 목록에서 파일과 폴더의 포커스 테두리가 양옆에서 잘리지 않도록 항목 안쪽에 표시합니다.

- 일반 대화와 Instant의 예약 판단에 키별 Markdown 지침, 최근 대화 최대 8턴과 관련 장기기억 최대 5건을 연결했습니다. 설정 → 일반 & Instant 대화 세션 → 대화 지침 및 장기기억에서 SCHEDULE.md를 편집할 수 있습니다. 서비스 채널과는 분리됩니다.

- 일반 대화와 Instant의 예약 의도 판단을 선택한 모델에 맡깁니다. 대화에서 예약 관리를 허용하면 “1분뒤에 안녕이라고 인사”를 포함한 사용자 메시지마다 모델이 예약 여부와 작업을 판단합니다. Gateway는 권한과 예약 대상을 검증하고 등록 결과에 초 단위 실행 시각을 표시합니다.

- iPhone 홈 화면 웹앱과 MaruiAndroid 2.6에서 같은 키의 예약 메시지와 Instant 자율 발화 알림을 함께 받을 수 있습니다. Android 수신 설정은 기기별로 관리하며, 알림을 누르면 해당 대화가 열립니다.

- 웹 설정과 키 관리의 편집·확인 창에서 본문과 하단 버튼을 분리했습니다. 긴 내용을 스크롤해도 저장·취소·서비스 관리 버튼은 그대로 보입니다. 항목별 추가·편집·제거·복사는 테두리 없는 아이콘으로 통일했습니다.

### 예약 및 자동 메시지 설정 화면

- 세션 필터, 예약 상태, 놓친 예약 처리, 실행 기록 필터에 기본 모델 설정과 같은 드롭다운을 적용했다.
- 예약 관리의 추가 버튼을 테두리 없는 + 아이콘으로 변경했다.
- 실행 기록 등 예약 설정의 선택 상자에서 포커스 테두리가 양쪽으로 넘어가지 않도록 안쪽에 표시한다.
- ‘Instant에서 AI 자율 발화 허용’ 항목을 다른 설정 화면과 같은 토글 스위치로 변경했다.
- AI 자율 발화의 하루 최대 횟수, 최소 간격, 판단 주기 입력값을 가운데 정렬했다.
- 설정과 예약 화면의 전환 기준을 창 너비로 통일했다. 40rem 이하에서는 전체 화면 메뉴를 거쳐 세부 설정을 열고, 그보다 넓으면 세로·가로 모두 왼쪽 메뉴와 오른쪽 본문을 함께 표시한다.
- AI 자율 발화와 알림 및 실행 화면에서 저장 버튼을 테두리 없는 텍스트로 바꾸고 하단에 고정했다. 설정 내용만 스크롤된다.

### 웹 서치 서비스 위임

- 일반 대화의 직접 웹 도구를 제거하고 일반 스킬의 `web.search`, `web.open` 작업으로 이전했다. 이전 세션의 직접 호출도 차단한다.
- 일반 채널 Markdown에 따라 같은 키의 활성 웹 서치 서비스에 공개 질문을 전달한다. 원문 발췌와 URL은 해당 작업의 결과 정리에 사용하고, 명시적인 기억 요청은 확인한 문장과 대조한다.
- 웹 서치 서비스의 기본 실행 시간을 15분으로 설정했다. 일반 대화 단계별 기본 시간은 5분으로 유지한다.

### 일반 대화 웹 조사

- 답변당 웹 검색과 페이지 열람을 각각 8회로 제한하던 코드를 제거했다. 기존 시간 제한과 취소 처리는 유지한다.

### 예약 및 자동 메시지

- 세션 정보의 닫기 왼쪽에 시계 버튼을 추가했다. 현재 세션의 실행 예정 및 일시정지 예약을 조회하고 빈 목록과 오류를 구분한다.
- 대화에서 자연어로 예약을 관리하고 설정에서 단순 메시지, AI 작업, 관리 서비스 실행을 예약할 수 있다. 서버 재시작 후 DB에서 예약을 복구한다.
- Instant 전용 AI 자율 발화는 키별로 켜고 끌 수 있다. 기본값은 꺼짐이다. 발화 직전에 권한과 설정, 사용자 활동을 다시 확인한다.
- 새 메시지 조회와 미확인 표시, 웹 푸시 구독을 추가했다. Gateway에 pywebpush가 필요하다.
- 실행 기록의 휴지통 버튼은 현재 키의 예약 및 자율 발화 기록을 DB에서 삭제하고 WAL을 정리한다. 예약, 대화, 당일 발화 횟수는 유지한다.

### 웹 대화 진행 상태와 백엔드 오류

- 질문 접수 후 경과 시간과 서버 준비, 모델 응답 대기, Codex 웹 조회 및 재시도 단계를 답변 위치에 표시한다.
- 백엔드가 제공한 오류 문구를 재시도 중에 표시하고 최종 실패 시 대화 기록에 보존한다. 인증 정보가 감지된 문구는 제외하고 1,500자를 넘는 원문은 줄인다.
- 세션 이벤트에 `turn.progress`를 추가했다. 데이터베이스 버전 36에서 `turns.backend_message` 열을 추가한다.

### 일반 대화 제목 자동 생성

- 웹에서 시작한 일반 대화의 첫 요청을 선택한 모델로 요약해 세션 이름으로 저장하고 대화 목록에 반영한다.
- 제목 생성이 실패하면 첫 요청 앞부분을 유지한다. 직접 지정한 이름과 Instant, 서비스 채널, 분기 대화의 이름은 변경하지 않는다.

## 2026-12-12 (KST)

### Instant 대화

- 새 일반 대화 버튼을 Instant 옆에서 일반 세션 제목 오른쪽 끝의 + 아이콘으로 옮겼다.
- Instant 아래 구분선과 고정된 세션 제목 사이의 여백을 일반 세션 제목과 맞췄다.
- 파일 수정·셸 명령 승인 방식, Instant 컨텍스트 유지 시간과 크기, 서비스 세션 모델에도 같은 드롭다운을 적용했다. 선택 칸 아래에서 목록을 스크롤하거나 방향키와 Enter로 항목을 선택할 수 있다.
- 일반 설정의 일반 대화와 Instant 대화에서 모델 목록을 선택 칸 바로 아래에 표시한다. 목록에 화면 글자 크기를 반영하고, 포커스 선이 잘리지 않게 안쪽에 표시한다. 각 항목의 이름은 ‘모델’로 줄였다.
- 데스크톱 설정 창을 넓히고 왼쪽 메뉴 이름이 한 줄로 표시되도록 조정했다.
- 대화 목록을 열거나 닫은 뒤 상단 버튼에 음영이 남는 문제를 수정했다. 터치 화면에서 버튼을 누른 후에도 마우스용 강조색이 유지되던 문제도 함께 수정했다.
- 세션 정보의 닫기 아이콘에서 테두리를 없애고 Instant 대화 기록 삭제를 오른쪽 아래의 빨간색 텍스트 버튼으로 옮겼다.
- 웹 대화 첫 화면에 키별 Instant를 추가했다. 상단 고양이로 일반 대화와 전환하고 ? 버튼에서 맥락 관리 기준을 확인할 수 있다.
- 일반 대화와 지침 및 장기기억을 공유한다. 답변 길이와 구성은 INSTANT.md에서 설정한다.
- 마지막 응답 후 30분이 지나거나 사용자가 명시적으로 요청하면 맥락을 초기화한다. 32K에 도달하면 다음 요청 전에 요약하고 대화창에 표시한다. 두 기준은 설정에서 바꿀 수 있다.
- 일반 설정에서 대화별 모델과 추론 강도, 화면 글자 크기를 선택할 수 있다. 대화 목록은 세로로 긴 화면에서는 전체 화면으로, 가로 화면과 펼친 폴드폰에서는 왼쪽 메뉴로 열린다. 화면 회전이나 창 크기 변경 시에도 자동으로 전환되며 태그와 더보기 기능을 유지한다.

## 2026-12-11 (KST)

### iOS · Android PWA 지원

- 루트 스코프(`scope: "/"`) Web App Manifest(`/manifest.webmanifest`)와 Android/iOS용 아이콘 세트(180×180, 192×192, 512×512, Safe Zone 적용 Maskable 512×512)를 추가했다.
- 채팅(`/conversions`), 업데이트 내역(`/conversions/updates`), 키 관리(`/keys`), 서버 안내(`/guides`) 모든 내부 페이지에 Manifest, `viewport-fit=cover`, Safe Area, 테마별 동적 `theme-color` 동기화를 적용해 iOS·Android PWA에서 내부 이동 시 브라우저 주소창 없이 독립 앱으로 유지되도록 개선했다.
- Service Worker(`/sw.js`)와 오프라인 안내 페이지(`/offline.html`)를 추가했다. `/v1/*` API·인증·SSE 스트리밍은 캐시하지 않고(Network Only), 앱 JS/CSS는 Network First, 아이콘·벤더 자원은 Cache First로 처리하며 새 버전 감지 시 입력 내용을 보호하는 새로고침 배너를 표시한다.
- **설정 → 세션 관리 → 일반 설정**에 PWA 실행 모드 표시 및 설치 버튼(`beforeinstallprompt`)·플랫폼별 설치 안내를 추가하고, [docs/PWA.md](docs/PWA.md) 문서를 작성했다.

### 서비스 조회 결과 동적 TTL 임시 캐시 및 일반 설정

- 일반 대화 세션에서 서비스(관리형 서비스, 앱 연결·마루이 서비스)로 조회한 읽기 결과를 일반 장기기억(`general_context`)과 분리된 임시 캐시에 저장하도록 추가했다.
- 질문과 응답 성격에 따라 `none`(실시간·오류·민감정보), `short`(15분), `medium`(6시간), `long`(7일)으로 TTL을 동적 분류한다. 쓰기·변경 요청이나 확인 대기 상태, 서비스 수정·일시중지·삭제 시 해당 서비스 캐시를 자동으로 비우며, "최신", "다시 확인" 같은 표현은 캐시를 우회해 서비스에 직접 조회한다.
- **설정 → 세션 관리 → 일반 설정** 메뉴를 추가했다. 전체 캐시 사용 여부(기본값 On)와 현재 등록·연결된 서비스별 캐시 적용 여부를 선택하고, 유효 캐시 건수 확인 및 캐시 비우기를 할 수 있다.
- 같은 **일반 설정** 화면에서 새 일반 대화를 시작할 때 자동으로 적용할 **기본 모델**과 **기본 추론 강도**를 지정할 수 있도록 추가했다.

### 웹 채팅 업데이트 내역 전용 페이지

- 대화 목록 하단(사이드바 푸터)에 업데이트 아이콘 링크를 추가했다.
- 클릭 시 로그인된 웹 채팅 내부에서만 접근할 수 있는 전용 페이지(`/conversions/updates`)로 이동해 `update.md` 문서를 Markdown으로 렌더링한 전체화면 페이지를 자연스러운 스크롤로 볼 수 있으며, 좌측 상단 `<` 버튼으로 이전 화면으로 돌아갈 수 있다.

## 2026-12-09 (KST)

### Gateway 키 관리 홈 버튼

- 키 관리 페이지 상단 오른쪽에 집 모양의 LLM 홈 이동 버튼을 추가했다. 로그인 화면과 키 목록에서 모두 사용할 수 있다.
- 운영 Gateway에 배포하고 키 관리 화면, 홈 버튼 스타일, LLM 홈 경로를 운영 HTTPS에서 확인했다.

### Gateway 메인 페이지 상단 메뉴

- 첫 줄에 앱 아이콘·이름과 키 관리 버튼을 배치했다. 대화하기, 마루이 제어, API 사용법, 지원 API는 그 아래 탐색 줄에 나란히 표시한다.
- 320~1440px 화면에서 상단 메뉴의 두 줄 배치와 섹션 링크를 확인했다. 운영 Gateway에 배포하고 새 메인 페이지와 CSS 응답을 확인했다.

### 마루이 자동 전달 시 대화 재개

- 같은 키에서 요청을 받을 수 있는 활성·온라인 마루이 대화를 우선 사용한다. 활성 후보가 없으면 온라인 대화 중 가장 최근에 사용한 유휴·만료 대화 한 곳을 재개하고, 재개 성공과 온라인 상태를 확인한 뒤 전달한다. 직접 닫은 대화는 재개 대상에서 제외한다.
- 운영 Gateway에 배포했다. 일반 웹 대화에서 보낸 검증 요청이 만료된 모의 마루이 세션 한 곳을 재개하고, 모의 실행 결과가 원래 대화에 표시되는 것을 확인했다.

### 웹 채팅 입력 단축키

- 메시지 입력창에서 Enter로 전송하고 Shift+Enter로 줄을 바꾼다. 한글 등 입력기에서 글자를 조합하는 동안에는 Enter로 메시지를 보내지 않는다.
- 운영 웹에 배포하고 운영 HTTPS에서 새 채팅 화면과 스크립트가 제공되는 것을 확인했다.

### Gateway 키 목록 레이아웃

- 키 이름과 `owner_…` ID에 각각 한 줄을 배정했다. 상태, 권한, 발급일과 복사·수정·폐기 버튼은 아래에 배치하고, 공간이 좁으면 속성과 버튼을 다음 줄에 표시한다.
- 운영 Gateway에 배포했다. 서비스 준비 상태와 운영 HTTPS에서 제공하는 키 관리 페이지, CSS, JavaScript를 확인했다.
- 복사·수정·폐기 버튼을 속성과 발급일 아래의 별도 줄로 옮기고 오른쪽 정렬로 고정했다. 운영 Gateway에 배포하고 서비스 준비 상태와 운영 HTTPS 응답을 확인했다.

### Gateway 키 영구 폐기

- 웹과 CLI에서 키를 폐기하면 키와 복사용 원본, 브라우저 로그인, 해당 키 소유의 Gateway 대화·요청 기록을 삭제하도록 변경했다. 운영 Gateway에서 기존 폐기 키 10개와 연결된 대화 3개, 요청 기록 15개를 삭제했다. 활성 키 11개는 그대로 유지된 것을 확인했다.

### Gateway 키 클립보드 복사

- 비밀번호로 로그인한 키 관리 페이지에서 보관된 키를 다시 복사할 수 있다. 신규 발급과 기존 키 모두 웹 화면에는 원문을 표시하지 않는다.
- 키 원문은 별도 볼륨에 저장한 암호화 키로 보호한다. 기존 키는 원본이 남아 있고 현재 인증 해시가 일치할 때 등록할 수 있으며, 폐기하면 복사용 원본도 제거한다. 운영에 배포했으며 원본이 확인된 기존 활성 키 2개를 복사 가능하게 등록했다.

### 웹 답변 복사 아이콘

- 웹 채팅 답변의 복사 글자를 종이 두 장이 겹친 아이콘으로 바꿨다. 답변 원문 복사와 화면 읽기용 버튼 이름을 유지한다. 운영 웹에 배포했다.

### 웹 대화의 날짜와 시간

- 사용자 메시지에는 Gateway 접수 시각, 답변에는 실제 응답 완료 시각을 한국 시간으로 표시한다. 일반 답변과 마루이 직접·자동 전달 답변에 적용하며, 대화를 다시 열어도 저장된 시각을 사용한다. 운영에 배포하고 모바일 화면에서 기존 메시지와 답변의 시각이 새로고침 후에도 한국 시간으로 표시되는 것을 확인했다.

### 일반 대화에서 마루이로 자동 전달

- 외부 실행 권한이 있는 키의 일반 웹 대화에서 모델이 명시적인 스마트홈 요청을 판별한다. Bearer 클라이언트는 `marui_auto_route: true`를 지정해 이 동작을 사용할 수 있다.
- 같은 키의 활성·온라인 세션만 후보로 검사하고, 여러 개이면 가장 최근에 연결된 한 곳을 선택한다. 전달받은 세션이 실행 전에 활성 상태를 벗어나면 실행을 중단한다. 결과는 요청을 보낸 원래 대화에서 확인한다.
- 자동 전달 흐름에 맞춰 웹 채팅의 마루이 전용 세션 선택창과 **기기 제어 대화 열기** 버튼을 제거했다. 일반 대화 목록과 기존 세션 링크는 유지한다.
- 운영 Gateway에 배포했다. 일반 웹 대화에서 보낸 검증 요청이 모의 마루이 단말 한 대로 전달되고, 실행 결과가 원래 대화에 돌아오는 것을 확인했다. 운영 메인 페이지와 웹 채팅에 변경이 표시되며 Android 앱 업데이트는 필요 없다.

### 마루이 외부 실행

- Gateway 키 생성·수정에 **외부 기기에서의 실행**을 추가했다. 기본값은 꺼짐이며, CLI에서는 키 생성 시 `--marui-execution`으로 켤 수 있다.
- 마루이 앱과 연결된 웹 대화에서 **마루이에서 실행**을 선택하면, 앱이 요청을 받아 SmartThings 등 연결된 기기를 제어한다. 앱이 돌아보낸 성공 또는 실패 결과를 같은 웹 대화 기록에 표시한다.
- 외부 실행 요청을 대화 세션별로 관리한다. 한 요청은 먼저 인수한 마루이 앱 한 대가 처리하며, 대기 중 만료된 요청은 실행하지 않는다.
- [Gateway 메인 페이지 소스](app/home_web/index.html)에 외부 실행 설정, 브라우저에서 보내는 절차, 다중 단말 동작, 앱의 루틴 시작 지연·백업·세션 재개와 관련 API를 추가했다.
- Gateway 테스트 23개와 Android 앱 컴파일을 통과했다. 운영 Gateway에 배포하고 메인 페이지 응답과 준비 상태를 확인했다. Toss_Front에 등록된 키의 외부 실행 권한을 켠 뒤, 기기를 제어하지 않는 테스트 요청이 앱에서 처리돼 같은 웹 대화로 돌아오는 것을 확인했다.

### 웹에서 기기 제어 대화 찾기

- 일반 웹 대화에 **기기 제어 대화 열기** 바로가기를 추가했다. 키에 외부 실행 권한이 있으면 같은 키로 연결된 마루이 대화만 표시하며, 현재 연결 상태도 구분한다.
- 웹 주소에 세션을 지정하면 로그인 또는 새로고침 후에도 해당 대화를 연다. 대화 목록에서도 마루이 연결 여부를 구분한다. 운영 Gateway에 반영했다.
- 외부 앱이 사용할 세션 목록 및 단건 조회 방법과 `marui_execution`, `marui_online`, `status`의 의미를 클라이언트 문서와 운영 메인 페이지에 추가하고 실제 페이지 응답을 확인했다.

### 웹 대화 오류 안내

- Codex가 지원되지 않는 도구를 호출했거나 연결 복구 대기 중인 경우, 일반 실패 메시지 대신 각각의 원인을 표시하도록 웹 대화 소스를 수정했다.

## 2026-12-04 (KST)

### Antigravity 연동

- Antigravity CLI를 별도 Docker 컨테이너에 추가하고 공식 ACP로 Gateway와 연결했다. Google OAuth 인증은 컨테이너의 전용 키링에 저장한다.
- Antigravity 대화 생성, 목록, 기록 조회, 재개, 분기, 닫기, 삭제, 응답 스트리밍과 취소를 지원한다. 대화별 모델과 추론 강도를 설정할 수 있으며, ACP가 보내는 경우 컨텍스트 사용량과 누적 비용을 표시한다.
- 권한이 있는 키는 `GET /v1/antigravity/models`로 로그인된 계정의 모델을 조회할 수 있다. Codex 채팅은 기존 OpenAI 호환 경로를 사용한다.

### Gateway 키 관리

- 기존 Caddy 인증서와 HTTPS `5447`을 사용하는 [웹 관리 페이지](https://localhost:5447/keys)를 추가했다. 같은 네트워크에서는 [LAN 주소](https://192.0.2.10:5447/keys)로 접속할 수 있다.
- 웹에서 키의 사용처를 지정하고 **Codex 전용**, **Antigravity 전용**, **둘 다** 중에서 발급 권한을 선택할 수 있다. 발급된 일반 키는 목록에서 사용처와 권한을 수정하거나 폐기할 수 있다. 키 원문은 발급 시 한 번 표시된다. 폐기하면 새 요청이 차단되고 대화 기록은 보관된다.
- 터미널에서는 `./keygen.sh list`로 발급 키와 권한을 확인한다. `./keygen.sh create android --antigravity`는 두 백엔드에 접근할 수 있는 키를 발급한다. 기존 키의 Antigravity 권한은 `allow-antigravity OWNER_ID`와 `deny-antigravity OWNER_ID`로 관리한다.
- 웹 발급 양식에서 사용처가 서버로 전달되지 않아 발급이 실패하던 문제를 수정했다.

### 웹 관리 비밀번호

- 웹 관리 페이지에 별도 비밀번호 로그인을 적용했다. LLMServer 폴더에서 `./keygen.sh web-password`를 실행해 **10~256자**의 비밀번호를 화면에 표시하지 않고 입력한다.
- 같은 명령으로 비밀번호를 변경하면 기존 웹 로그인 세션이 만료된다. 앱과 API에서는 기존 Gateway 키를 사용한다.

### Android 앱 1.4

- 모델 메뉴에 권한이 있는 Codex와 Antigravity 모델을 개별 항목으로 표시한다. Antigravity는 첫 질문 전에 모델을 선택할 수 있으며 대화 중 모델을 바꾸면 다음 질문부터 적용된다.
- 기존 앱과 동일한 서명으로 Android 1.4 APK를 빌드했다.

### 홈페이지와 API 안내

- [홈페이지](https://localhost:5447/homes)에 서버 기능, Gateway 키 발급 절차와 `/keys` 링크, Codex·Antigravity의 HTTPS 요청과 응답 예제, 지원 API 31개를 정리한 표를 추가했다.
- 브라우저에서 루트 주소 `/`를 열면 `/homes`로 이동한다. 홈페이지의 **대화하기** 버튼은 `/conversions`를 연다.

### 웹 채팅

- [웹 채팅](https://localhost:5447/conversions)에서 Gateway 키에 허용된 모델과 추론 수준을 선택한다. Codex는 새 대화에서 설정하고, Antigravity는 기존 대화에서도 설정을 바꿀 수 있다.
- 대화 목록, 기록 조회, 재개, 분기, 이름 변경, 확인 후 삭제, 답변 스트리밍·중지·복사를 지원한다. 세션 정보에는 모델·추론 수준·상태를 표시하고, 보고된 경우 Antigravity 컨텍스트 사용량과 한도 또는 Codex의 최근 응답 토큰 수를 보여준다.
- Gateway 키를 한 번 등록하면 같은 주소와 브라우저에서 로그인 쿠키가 30일간 유지된다. 연결 해제, 쿠키 삭제, 키 교체·폐기 또는 만료 후에는 다시 등록한다.
- 모델·추론 드롭다운과 같은 줄에 위쪽 화살표 전송 버튼을 배치했다. 응답 생성 중 입력창이 비어 있으면 같은 자리에 채워진 사각형 중지 버튼을 표시한다. 질문과 답변은 제목, 목록, 인용문, 표, 코드 블록 등 Markdown 문법을 지원한다.
- 모바일에서는 메뉴 바깥을 터치하면 열린 패널이 닫힌다. 대화 목록은 왼쪽으로, 세션 정보는 오른쪽으로 스와이프해서 닫을 수 있다. 패널 안에서는 세로로 스크롤할 수 있다.

### 검증

- 내부 두 주소의 HTTPS `5447` 응답을 확인했다. 웹 키 발급·권한 변경·폐기, 비밀번호 로그인·로그아웃·변경에 따른 세션 만료를 테스트했다. 비밀번호 9자는 거부되고 10자는 설정과 로그인이 성공했다.
- 실제 Antigravity 계정에서 모델 8개를 조회했고, Gemini 4 Carbon으로 대화를 생성한 뒤 Gemini 4 Neon으로 전환했다. 실제 답변 생성과 휴대폰 동작 검증은 남아 있다.
- 운영 HTTPS에서 홈페이지 이동, 모델 조회, 쿠키 로그인과 연결 해제를 확인했다. 테스트 브라우저에서 저장 대화 이어가기, 스트리밍, 응답 중지, Markdown, 이름 변경과 삭제를 확인했다. 양방향 스와이프와 바깥 터치는 동작 테스트로 확인했다.
