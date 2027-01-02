# 마루이 · Windows 네이티브 채팅 (`MaruiWindowsNative`)

로그인 화면의 **Gateway 키 관리** 또는 대화 메뉴의 **키 관리**에서 서버 주소를 확인하고 관리 비밀번호로 로그인하세요. 관리자 세션은 채팅 세션과 분리됩니다. 좁은 창에서는 키를 선택하면 상세 화면으로 이동합니다. 720 DIP 이상에서는 목록과 상세 정보가 나란히 표시됩니다. 이름과 사용처로 검색할 수 있습니다.

오른쪽 위 **새 키 만들기**에서 이름과 사용처를 입력하고 모델을 하나 이상 선택해 발급하세요. 목록의 복사·편집 아이콘이나 상세 화면에서 작업할 수 있습니다. 목록과 상세에는 키 끝 네 자리만 표시합니다. 이전 서버 또는 미보관 키는 모두 가립니다. **키 복사**를 누를 때만 원본을 요청합니다. 서버에 원본이 없으면 복사할 수 없습니다. 보호된 키는 편집할 수 없습니다. **편집**으로 이름, 사용처, 모델 접근 권한을 변경해도 러너 설정과 기본 지침은 유지됩니다.

Windows 앱에서는 카드 입력칸을 한 번 클릭한 뒤 바로 입력할 수 있습니다. ‘펼치기’로 연 창을 닫으면 입력한 값이 채팅 안의 같은 카드에 남습니다. 카드를 펼쳐 둔 상태에서도 원래 채팅 창을 사용할 수 있습니다.

Chat opens with the latest 30 turns. Scroll up near the top to load the previous 30 without losing your reading position. Timeline chat loads 30 topics by last activity, keeping each original question and its follow-ups together. A long topic can contain more than 30 turns. This affects display only. Model context, stored history and memory rules stay unchanged.

Use + on the left of a timeline reply to attach photos or files. Each thread keeps its own draft, separate from new topics. Select a pending file’s remove control to detach it. Incoming AI replies keep the current editor active.

In Settings → 채팅창, adjust AI 답변 줄간격 and 사용자 요청 줄간격 independently from 90% to 160%. Each device saves its own values. 줄간격 초기화 restores both to 100%. Conversation pinning uses the dedicated Gateway pin action on updated servers. On eligible execution cards, 자동 승인 saves future tool approval. 비밀값 자동 승인 is a separate decision for the account link. Temporary secrets remain single-use.

When linking a vault account, choose manual (default), conditional or automatic secret approval. Automatic approval applies to future uses of the link. Tool execution approval is separate. Temporary secrets have no persistent policy. The drawer’s outlined new chat button follows the active theme.

Timeline follow-up questions use a theme-colored line. After secure input, the answer continues under the same topic without an extra user question. Clarification replies stay in that topic. Windows shows the Marui icon and name, animated dots, elapsed time and the current step until the run finishes.

> © 2026 마루랑 루이. All rights reserved. · Developed by 송영준 (Yeongjun Song)

`server/MaruiAndroidNative` (`v1.1.0`)의 UI/UX, 화이트 테마 11종, 의도 칩, 시각화 카드 및 Gateway API 계약을 Windows 데스크톱 환경에 맞춰 독립 구현한 C# · .NET 8 · WPF 네이티브 애플리케이션입니다.

## Window and chat controls

- Settings Back, Escape and mouse Back move up a level. Switching between neighboring categories never adds a Back step. Mouse Forward reopens the child. The split menu and its selected page count as one level. Text size does not determine the navigation width.
- Open 개인화 Rule for personal documents. Expand 장기기억 검색 폴더 to exclude folders and their descendants from automatic search across devices. Direct file access remains available. Top-level files open directly. Tool and external memory permissions remain in a separate policy document.
- Use the two schedule filters or the add button. Task Runner shows disk usage and connection state. The friends page separates requests from shared chats.
- Use + in 개선 요구사항 to enter a title (up to 50 characters) and content (up to 1,000). All authenticated Gateway users can edit and delete. The pencil opens the full text.
- Conversation timestamps use Korean time. Transcript text and the composer fill the pane. Embedded cards respect the configured percentage.

- Both message editors wait for IME composition to finish before accepting Enter to send. Shift+Enter inserts a line break. Active tray cards follow the main window when it moves across displays.

- Open 글꼴 → 글꼴 라이선스 to read the bundled font licenses. Tool Runner shows a segmented ring for shared execution slots.
- Adjust card width in 1% steps and preview card text and chip colors. Choose a theme by keyboard or mouse. Combine SDK category buttons with search. Tool Runner separates slot usage and queue statistics. The attachment limit saves on slider release and rolls back on failure.

- Tray notifications follow the main window monitor. Use arrow keys and Home or End in the tray menu. Dialogs use the owner display for sizing.

- Up to three draft files stay visible. For larger drafts use the +N button to see the rest. A single 첨부 파일 button expands downloads below each visualization. Duplicate names show their order. Chip editing and chat renaming use themed dialogs.

- Settings keep edited notification values available for retry. Saving merges edited fields into the latest settings. Vault search shows compact rows with account-specific edit and delete actions.

- General settings show the reasoning levels offered by each model. Storage separates conversation deletion and attachment cleanup. Open feedback to browse older reports and write a public suggestion inside the app.

- 예약 및 자동 메시지 opens four pages. Use 저장 for execution preferences. Alert switches save immediately. Enter quiet hours in Korean time (HH:mm) and press Enter or leave the field. If saving fails, select 다시 시도. Expand an active or paused schedule with a notification preference to change 실행 결과 알림 for that schedule. PC reception and test delivery are local. Review the selected Runner file, update permission and any follow-up steps before saving a tool schedule.

- Select a skill to open its aligned file list. Open a file to rename or delete it. Use 스킬 저장 in the footer to commit edits. Both ZIP actions export the saved version.
- Scroll the seven skill tabs horizontally. Use the plus icon to create or import a skill. Open files for preview, then use the pencil to edit. Search Gateway SDK by namespace and select a function to inspect its contract.

- Secret 및 Key opens 비밀값 목록, 도구 연결 관리 and 사용 현황. Select links to detach or change approval policy. Check the affected schedules before saving. The host window requests capture protection during secret entry.

- Task Runner separates status, file browsing and folder usage. Select files for batch operations. Attach a file to the current general conversation without sending it. Tool Runner shows occupied and free slots and the longest wait.

- Settings show navigation beside the selected page above 640 DIPs wide or at least 600 DIPs wide and 480 DIPs tall. Shrinking the window keeps the open form. The color picker stays inside the settings panel.

- Ctrl+N opens the conversation format picker in the focused pane. Ctrl+L focuses its editor. Ctrl+B toggles the conversation list. Ctrl+, opens settings. Esc returns one settings level.
- The app restores the saved window on a connected display and moves an unreachable title bar back to the primary work area after a monitor is disconnected.

- Right-click a home shortcut to change its optional label and request. Up to three shortcuts are stored for each account.
- Use /status for session information, rename and branching. Use /usage for remaining or used quota. Queued server turns offer 즉시 보내기 and 대기 취소.
- The calendar, reservation inbox and notification preferences use the current Gateway contracts. Check a failed or uncertain action before repeating it.

- If the first setup card appears, choose 제출 to save the three profile fields or 다음에 하기 to accept the defaults. Shared conversations hide the card.
- In 의도 칩, choose 편집 to change the title (1–40 characters) and up to two distinct keywords (1–16 characters each). 다시 보내기 asks before replacing a different draft.
- A rejected message returns to its editor. If a newer draft occupies the editor, clear it before selecting 초안 복원 in the same conversation. Verify uncertain delivery in the conversation before manually retrying. Drafts are held in memory and cleared on logout.
- Open 대화 세션 to see pinned chats, tags, friend chats and general chats. Use 더 보기 to load more sessions. Open a row’s ⋯ menu to pin, tag, rename or split a chat. Deleting a private chat or resetting a shared chat requires confirmation.
- Choose 태그 → 새 태그 만들기, enter a name, choose a color, then select 저장 and 적용. Tag creation, edits and deletion take effect immediately. Select the new tag and press 적용 to add the current chat. 취소 discards pending membership changes. Use 친구 관리 to review 받은 요청 or cancel 보낸 요청. Tags remain local to this PC, Gateway address and key. Pins come from the server.
- Dropdowns use the current theme. Live answers and saved history use the format saved with each conversation. If a stream is interrupted, the app checks the turn status without resending the request.

- Switches use a neutral gray track in all themes. Today and the selected calendar date use white or black text based on the background contrast.
- AI answer tables reflow when a pane changes width. Drag across one AI answer and press Ctrl+C to copy the selection as Markdown. Ctrl+A inside the answer selects its full source. Use the code block copy button for just the code.
- In timeline chats the new topic button has its own row below the thread inputs. Result center cards have black outlines in every theme. Unread titles use bold type.
- Tab navigation shows a focus outline on icon and text buttons. Mouse clicks show brief press feedback. Intent chips and answers have equal side margins, and the card width setting applies to cards within the answer column.

- Windows 11 draws the main window border, shadow and rounded corners. Windows can use square corners when maximized, snapped or running in a virtual desktop. The title bar keeps the Windows pin, minimize, restore and close actions.
- The chat list docks from 900 DIPs when there is space. On smaller windows, open it with the menu button and dismiss it by clicking outside or pressing Esc. The calendar also overlays the chat when space is limited. Split view needs 800 DIPs of content width. Shrinking below that hides the second chat until the window widens.
- Scroll up to read earlier messages during generation. Return to the bottom to follow the answer again. Scroll indicators fade after movement and widen under the pointer.
- Choose **대화 목록 → ＋ 새 대화 시작**. **메신저형** shows messages in time order. **타임라인형** groups replies and follow-ups under request chips. Select a tile to start, or choose **취소** to keep the current conversation and draft. The first send saves the format with the session so it follows you across updated clients. Older conversations without a saved format use the previous preference on each device. Friend chats stay in messenger view.

- Scroll down in 메신저형 or 타임라인형 to slide the top bar out of view. Scroll up anywhere in the conversation to bring it back. A pinned request chip follows the visible edge of the bar. On Windows, move the pointer to the top edge to reveal the window controls.
- In 타임라인형, use the pencil for a new topic and Esc to fold the editor without clearing its draft. Use 설정 → 화면 및 테마 → 테마 → 의도칩 배경색 to save a six-digit HEX color or restore the default. Existing font preferences are preserved.
- HTML previews use the same WebView when expanded and restored. Changing themes keeps the live HTML form. This does not save a draft to the server.

## Settings and files

- Settings opens inside the chat window. Narrow layouts use the entire content area. Larger layouts show a centered card. Esc returns one level and the close icon dismisses settings.
- Expand the original request with the right arrow to see sent files, including photos. The chip shows up to five lines of the original request. Scroll inside it to read the rest. Select a bold, underlined filename in the chip to open a full-screen preview. Filenames are 10% larger than the original text. Messenger and follow-up links still save files.
- Preview photos, PDFs, text and audio. Office and Hangul documents show extracted text, archives show file lists and videos show the first stored frame. Browsers without a PDF viewer show extracted text when available. Text previews show up to 250,000 characters. Unsupported files and uploads over 50 MiB do not open or download automatically.
- Select a completed answer’s token summary to expand input, cache, output and reasoning counts in place. Cached input and reasoning output are included in their respective totals. Follow-up questions show the author, time and copy action above the bold request.

- In 일반 옵션, choose 14–22 px and adjust the per-message attachment limit. Release the slider to save. A failed save restores the previous value. 채팅창 applies changes immediately and supports 40–100% card width, 12–24 px card text and 화면 글자 크기 따르기.
- Open 대화 세션 → 기억문서, select a document and use 편집 to open its source. Saving uses the loaded revision. Reload after a conflict.
- In 저장공간 관리, review session sizes before clearing attachments. The operator-only 프록시 및 패키지 저장소 page affects all keys. Enter addresses without credentials.

## Skills, credentials and schedules

- In 스킬 라이브러리, select a tab to find skills, tools, installation records and verification settings. Review a folder or ZIP before installation. Save file edits in the editor and then save the skill. Manual tool runs use the current private conversation. Review permissions before granting access.
- In Secret 및 Key, use 비밀값 목록 for protected fields, 도구 연결 관리 for scope and account mapping, and 사용 현황 to inspect affected tools and schedules. Existing secret values stay hidden. Review schedule impact before changing a link.
- In Task Runner, review workspace files and capacity. Workspace cleanup and reset require the exact confirmation phrase and a current server ticket.
- In 예약 및 자동 메시지, choose 예약 관리, 실행 설정, 예약 실행 내역 or Gateway 실행 기록. Schedule times and quiet hours use Korean time. Calendar edits distinguish one occurrence, future occurrences and the whole series. Confirm overlaps before saving.
- The [comparison checklist](UI_PARITY.md) records the original differences, implementation notes and remaining device checks.

## Gateway 연결

로그인 화면에서 Gateway 서버 주소와 해당 서버에서 발급받은 키를 입력합니다. 예를 들어 `https://chat.example.com:8443`처럼 입력하세요. 호스트 이름이나 IP만 입력하면 HTTPS 5447 포트를 사용하고, `https://`로 시작하는 주소에 포트를 생략하면 443을 사용합니다. 경로는 넣지 마세요. 서버를 바꾸려면 설정에서 로그아웃한 뒤 새 주소와 키를 입력하세요. 주소를 수정하면 입력 중인 키가 지워집니다. 로그인 성공 후 주소와 키를 Windows DPAPI로 함께 암호화합니다. 이전 버전에서 저장한 키는 기존 서버에서만 자동 로그인에 사용합니다.

### Windows certificate selection

- Leave **서버 루트 CA** empty to use the current Windows trust settings, including trusted enterprise CAs. **선택 해제** restores this default.
- For a private Caddy deployment, obtain a single public root certificate from its administrator. On the server, run the following in the Compose directory.

```sh
docker compose exec -T caddy cat /data/caddy/pki/authorities/local/root.crt > gateway-root.crt
openssl x509 -in gateway-root.crt -noout -fingerprint -sha256
```

- Enter the HTTPS address first. Choose **CA 파일 선택** and open the public root file (.crt, .cer or .pem, PEM or DER, up to 64 KiB). Compare the displayed SHA-256 fingerprint with the administrator's value before connecting. Never transfer a private key. **내장 CA** selects the original deployment's bundled Caddy root.
- A selected root is the only trust anchor for this connection. The server certificate must cover the entered hostname or IP and be valid. The server must provide its intermediate certificates. The app does not change the Windows certificate store or browser settings.
- Editing the address clears the pending key and CA. Successful login stores the address, key and trust choice together under Windows DPAPI for automatic login and notifications. The app stores the public certificate itself, so the file can be moved. Logout removes the saved login. To replace a rotated root, log out or choose a new file after failed automatic login and re-enter the key.
- Old credentials for the original default server use the bundled CA. Other legacy addresses start with Windows trust.

## Editing visualization cards

Click a text field to edit it in place. A date field can open an in-card calendar when the browser blocks a scripted picker. Use 이전 and 다음 to change months. 취소 keeps the original date. Editing defers transcript reconstruction until the field loses focus. The primary input and follow-up editors use a contrast-adjusted outline that changes on focus.

## 설치 파일과 자동 버전

Right-click the Windows tray icon and choose **업데이트** to check now. The app checks GitHub Releases directly every six hours, beginning on the first timer tick if due. **NEW** stays visible when a newer release is available. Review the version and notes and confirm before downloading and restarting. Finish active chats and clear or send drafts first. Install the first GitHub-enabled Windows version manually from [Releases](https://github.com/syj5385/MARUI-AI/releases). The app uses the latest stable release containing `windows-update.json` and the matching EXE. If GitHub is unavailable, try again later. Windows has no Gateway update path. No forced updates.

[GitHub Releases](https://github.com/syj5385/MARUI-AI/releases)에서 제목에 Windows가 포함된 최신 릴리스의 `MaruiWindowsNative-Setup-X.Y.Z.exe`를 받습니다. 같은 이름의 `.exe.sha256` 파일로 무결성을 확인할 수 있습니다.

`main`에 앱 소스나 설치 프로그램 변경이 반영되면 기존 정식 릴리스의 Windows 설치 파일 중 가장 높은 패치 번호를 1 올립니다. 첫 자동 게시 버전은 1.1.1입니다. 더 높은 주·부 버전을 시작할 때는 앱 프로젝트의 `Version`에 새 `X.Y.0`을 지정합니다. 자동 증가분은 소스에 커밋하지 않습니다. PR 빌드는 게시 전 후보 버전을 검증하며 릴리스를 만들지 않습니다.

## 주요 특징 및 Android 대비 차이점

- **의도 칩**은 테마를 바꿔도 검은색 테두리를 유지합니다.
- The summary, time and arrow share a single line. Tags fit between the summary and time when space allows. If any tag would shorten the summary, all tags move below it. The first tag stays mint and the second stays lavender across themes. Select the summary to collapse or expand the answer and follow-ups. The line on the left connects each chip to its replies. The marker shows ＋ for collapsed replies and − for expanded replies. Follow-up questions have a short line beside ‘나’. The right margin stays narrow. Use the right arrow to show the request and its copy, resend and edit icons. Both buttons support Enter and Space.

- **상단 바 창 제어**: 우측 상단 달력 아이콘 오른쪽에 **화면 고정(Always-on-Top) · 최소화 · 최대화/복원 · 닫기** 4개 버튼을 배치했습니다.
- **시스템 트레이 & 커스텀 우클릭 메뉴**:
  - 닫기(`✕`)를 누르면 앱을 종료하지 않고 시스템 트레이로 최소화해 알림 수신을 유지합니다.
  - 트레이 아이콘을 우클릭하면 현재 테마가 반영된 **둥근 모서리 사각형 메뉴**가 **최하단이 트레이 아이콘 바로 위**에 맞닿도록 열립니다.
  - 트레이 메뉴에서 **마루이 열기 · 화면 고정 · 알림 수신 · Windows 시작 시 자동 실행 · 완전 종료**를 바로 제어합니다.
  - After waking or unlocking Windows, the tray icon automatically re-registers. Right-click to reopen the menu and press Esc to dismiss it.
- **마루이 트레이 알림** uses the current app theme and the existing Gateway feed. Choose 설정 → 알림 설정 → 마루이 트레이 알림 → 테스트 알림 보내기 to preview a card. The tray switch controls incoming notifications.
  - Up to three cards appear near the lower-right corner of the primary work area. Each closes after seven seconds. Hover to pause the timer. Click the body to open the conversation or execution result, or use the close icon to dismiss it.
  - The app must be running. These cards do not appear in Windows Notification Center. Turning off notifications, logging out or exiting clears visible and queued cards. The Gateway sound flag controls the notification sound.
- **보안 저장 & 캡처 차단**:
  - Gateway 키는 Windows **DPAPI**(`CurrentUser`)로 암호화 보관하고, 기본적으로 Windows 신뢰 저장소를 사용합니다. 별도 CA는 로그인한 서버에만 적용합니다.
  - 보안 입력(Vault) 편집 및 Secret 설정 화면에서는 Win32 `SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE)`로 화면 캡처를 자동 차단합니다.
- **미디어 & 첨부**: 사진 뷰어에서 **저장** 및 **클립보드 복사**를 지원하며, 입력창 드래그 앤 드롭과 `Ctrl+V` 이미지 붙여넣기를 지원합니다.
- **앱 아이콘**: 흰색 배경 마루이 아이콘 단일 고정입니다.
- **Windows 제외 항목**: Android 스마트폰 전용 기능(앱 알림·문자 SMS 수집 `스마트폰 데이터`, Android 홈 화면 위젯, 앱 아이콘 전환, 자체 강제 업데이트)은 제외했습니다.

## 프로젝트 구조

| 경로 | 역할 |
| --- | --- |
| `src/MaruiWindowsNative.Core/` | 플랫폼 독립 코어 (`GatewayClient`, `EventStreamParser`, `AttachmentPacker`, `ThemeCatalog`, `IntentTimelineGrouper`, `MarkdownDocumentParser`, `NotificationPoller`, `ImageDiskCache`, `LocalPreferences`, `TrayAnchorCalculator`) |
| `src/MaruiWindowsNative.App/` | WPF 네이티브 UI, WebView2 격리 시각화 카드, DPAPI/CaptureGuard/StartupRegistry/SingleInstance/Tray/Notification 플랫폼 계층 |
| `tests/MaruiWindowsNative.Tests/` | xUnit 단위 테스트 (테마 11종, Gateway/SSE/알림 폴링/첨부 프레이밍, 의도 칩/Markdown, 트레이 좌표 계산, 이미지 캐시) |
| `installer/MaruiWindowsNative.iss` | Inno Setup 설치형 `.exe` 스크립트 (`MaruiWindowsNative-Setup-X.Y.Z.exe`) |

## 빌드 및 설치 파일 생성 (Windows / GitHub Actions)

Windows 10/11 환경(.NET 8 SDK + Inno Setup 6)에서 다음 명령으로 테스트·빌드·설치 `.exe`를 생성합니다.

```powershell
cd server/MaruiWindowsNative
dotnet test tests/MaruiWindowsNative.Tests/MaruiWindowsNative.Tests.csproj -c Release
dotnet publish src/MaruiWindowsNative.App/MaruiWindowsNative.App.csproj -c Release -r win-x64 --self-contained true -o publish/win-x64
iscc installer/MaruiWindowsNative.iss
```

GitHub Actions(`.github/workflows/pr-check.yml`, `.github/workflows/windows-build.yml`)의 `windows-latest` 러너에서도 동일한 테스트·빌드·설치 `.exe` 아티팩트 생성을 자동으로 검증합니다.


### Skill access to memory

In private general chat, installed skills can use declared memory operations across this key’s ordinary memory folders, including folders excluded from search. This includes file creation, reading, appending, editing and deletion. Previous path restrictions no longer apply. No separate memory approval is required on first use or after edits. Review network-enabled tools before connecting them because they can send documents externally.

### Choice cards in private chat

Select an option, add a comment or enter a comment alone, then press **답변 보내기**. The card closes on acceptance. The assistant receives the full answer. Only your comment appears in your bubble, including after reopening the chat. The original response remains in the model history. Earlier submissions keep their existing display.

### Approving new SDK operations

Review the added operations on a skill edit or restore card. **수정 및 이후 실행 허용** authorizes the edit and future runs of the tools gaining operations after verification and saving. The card does not start a run. Additional operations require a fresh decision. Package installation, account checks and disabled tools keep their existing rules.

### 시각화 카드 열기

시각화 카드를 열기 전에는 검은 테두리의 흰색 표지에 포스터 아이콘과 제목이 표시됩니다. 제목 아래에는 답변 완료 시각이 한국 시간으로 표시됩니다. 완료 시각이 없으면 요청 시각을 사용합니다. 오른쪽 아래 ‘열기’를 누르면 대화 안에서 본문을 볼 수 있습니다. 오른쪽 위 ‘펼치기’로 바로 크게 볼 수도 있습니다. 큰 화면을 닫으면 이전 상태로 돌아갑니다. 열어 둔 상태는 현재 대화방을 나가면 초기화됩니다. 보안 입력, 승인 요청과 실시간 영상은 기존 방식으로 표시합니다.

## Live development cards

Marui Developer opens a live progress card in the original chat. Use 작업 기록 to inspect stages. Select 작업 취소 and confirm to request a stop before publication. Wait for cancellation to be acknowledged. Ask in the original chat to resume. The same card displays the verified PR link after publication.

In General Settings, use 개발 작업 모델 to select separate models and reasoning levels for analysis, local edits, PR implementation and independent review. The registered Mac supplies the supported choices. Changes apply on the next start or resume. 추천값 복원 resets all four. The chat also shows a detailed result.
