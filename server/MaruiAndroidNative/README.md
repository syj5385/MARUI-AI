# 마루이 · Android 네이티브 채팅

[모바일 설계서](../docs/app/README.md)를 기준으로 만든 첫 독립 Android 프로젝트다. 앱 이름은 **마루이**, applicationId는 `kr.marui.chat.nativeapp`이다. 기존 MaruiAndroid와 함께 설치할 수 있다. 기존 앱의 암호화 키와 기기 설정을 가져오지 않으므로 최초 실행 시 Gateway 키를 입력한다.

런처는 서버 앱 아이콘의 산타 모자 쓴 고양이 두 마리다. 채팅 상단은 서버의 중앙 고양이 SVG 도형을 테마 색으로 그린다. Instant에서 누르면 새 일반 대화가 열리고 다른 대화에서 누르면 Instant로 돌아간다.

## 빌드와 실행

이 폴더를 Android Studio에서 연다. JDK 17, Android SDK 35, Build Tools 35.0.0을 사용한다. Android 8.0(API 26) 이상이 대상이다. 최초 빌드의 의존성 및 Robolectric 테스트 이미지 다운로드에는 인터넷 연결이 필요하다.

```sh
./gradlew :app:assembleDebug :app:testDebugUnitTest :app:lintDebug
```

디버그 APK는 `app/build/outputs/apk/debug/app-debug.apk`에 생성된다. 서명 키를 프로젝트에 포함하지 않는다. 배포용 서명과 업데이트 정책은 별도다.

서버 주소는 기존 Android 앱과 같은 `Gateway.ORIGIN`이다. 서버 교체 시 `res/xml/network_security_config.xml`의 허용 호스트 및 `res/raw/caddy_root_ca.crt` 공개 CA도 함께 확인한다. 키 발급과 서버 안내는 외부 브라우저에서 연다. 로그인 성공 후 Android Keystore로 암호화한 키로 자동 연결한다. 앱 알림은 설정 → 예약 및 자동 메시지 → 알림 및 실행에서 별도로 켠다.

## 화면 수정 위치

기준 경로는 `app/src/main`이다. 화면 뼈대와 동적 행 모두 XML에서 inflate한다. LinearLayout이 기본이고 목록에는 RecyclerView, 겹치는 상단·빈 화면·분할 버튼에는 FrameLayout을 사용한다. 시각화 카드의 HTML 본문만 별도의 WebView에서 표시한다. 채팅·설정·재생·승인은 Android View를 사용한다.

|영역|XML 또는 데이터|Java (java/kr/marui/chat)|
|---|---|---|
|시작·로그인·상단|activity_main, view_login, view_header|MainActivity, Gateway, GatewayKeyStore|
|대화 목록·태그|view_drawer, item_shortcuts, item_session|Sessions|
|기록·작성·대기|view_chat, view_composer, item_message, item_downloads|Chat, Transcript, EventStream, RunWatcher|
|테마·크기|assets/ui.json, values, item_theme, item_slider|Appearance|
|설정 공통|view_page, view_choices, item_setting, item_choice, item_input, view_editor|Page, Settings|
|도구·예약·서비스|공통 페이지와 선택·입력 행|Tools, Automation, Settings|
|사진·첨부·알림|item_image, ic_message|Media, ChatImageProvider, SkillFolderReader, MessageService|
|시각화 카드|item_preview, item_html, assets/preview.html|Previews, HtmlPreview|
|동영상·오디오·실시간 영상|item_player, item_live_frame, item_preview|VideoPreview, LivePreview, Gateway|
|실행 승인·보안 입력·공동생활비|item_approval, item_action, item_input, view_page|Approvals, ApprovalActions, Cards, Expense|

## 구현 범위

- 일반·Instant 대화, 서비스 기록, 모델과 추론 설정, 전송과 SSE 응답, 중지·대기·즉시 보내기·재전송, Plan과 승인, 추가 질문, 목록 고정·이름·분기·삭제·태그 및 두 창을 제공한다.
- Markdown 답변과 표, 펼치기·복사, 사진·영상 프레임·문서 첨부, 원본 다운로드·사진 공유, 도구 질문과 일부 실행형 카드, 공동생활비 확인·저장과 보안 입력을 제공한다. 실행형 편집은 해당 응답에서 네이티브 상세 화면으로 연다.
- 20개 테마와 시스템 자동 선택, 글자·카드 크기, 기본 모델과 캐시, 지침·장기기억, 예약·자율 발화·앱 알림, 서비스 세션, 스킬·도구·계정·SDK·Runner 등 설정의 12개 진입 메뉴를 제공한다.
- 서버의 기존 API와 권한·승인 규칙을 사용한다. 모델 요청을 앱이 키워드로 분류하지 않는다. 계정 연결과 외부 저장은 각각 서버의 결과로 확인한다. 시각화 카드 복원은 읽기부터 하고 외부 쓰기를 자동 재실행하지 않는다.

## 웹과 남아 있는 차이

- YouTube 내장 플레이어와 외부 웹사이트 삽입은 지원하지 않는다. 일반 링크는 외부 앱으로 연다. 카드에서는 자체 포함된 HTML과 인라인 CSS·스크립트를 사용한다. 외부 라이브러리나 원격 이미지를 직접 불러올 수 없다.
- 기기에서 지원하지 않는 코덱, 서버 변환 실패, 4 MiB를 넘는 HTML 미리보기는 원본 첨부로 확인한다. 실시간 카메라와 Runner는 무음 JPEG 프레임을 이용하며 임의 RTSP 주소나 HLS 재생 목록을 앱에 직접 입력하는 기능은 없다.
- 설정은 좁은 화면의 단계별 탐색을 중심으로 구현했다. 넓은 화면의 설정 2열, 모든 모션, 일부 카드의 인라인 편집·복원과 웹의 모든 키보드·제스처 동작까지 동일하지는 않다.
- 예약의 후속 도구 검토·재계획과 Runner 입력, 서비스 생성 전 문서 초안, 스킬 버전 복원·공유 승인, 도구 일괄 작업과 상세 정책, 기존 비밀값의 복잡한 필드 대응과 연결 편집, Runner의 다중 파일 관리·휴지통 등은 일부만 제공하거나 웹에서만 지원한다.
- 웹의 PWA 설치·웹 푸시와 기존 WebView 로컬 데이터 이전은 포함하지 않는다. 일반 설정·대화·예약은 같은 서버 계정의 데이터를 읽고 태그·표시 설정과 전송 전 초안은 기기에서 관리한다. 프로세스 종료 후 작성 중인 초안 복원은 지원하지 않는다.

실기기 검증 범위와 주요 변경은 [작업 기록](CHANGELOG.md)을 참조한다.

## 0.3.0 · 시각화 카드와 영상

- 일반·Instant 대화 등에서 서버가 제공한 HTML 미리보기를 답변 안에서 확인한다. **펼치기**로 더 넓게 보고 돌아올 수 있다. 테마를 바꾸거나 첨부 파일 목록을 열어도 입력 중인 화면을 다시 로드하지 않는다. 화면 밖의 카드가 메모리에서 해제되거나 대화가 바뀌면 카드가 서버에 저장한 상태만 복원할 수 있다.
- HTML 문서는 네트워크와 기기 파일 접근을 끈 WebView의 sandbox iframe에 표시한다. 로그인 쿠키는 네이티브 통신에서만 사용한다. 카드별로 허용된 상태 읽기와 저장, 도구 실행 요청을 구분한다. 실행 요청은 원래 첨부의 controls에서 입력 정의를 조회하고 Android 확인 화면을 거친다. 보안 입력과 기존 계정 승인은 네이티브 화면을 사용한다.
- **동영상 재생** 또는 **오디오 재생**을 누르면 Media3로 서버 미리보기를 재생한다. 원하는 구간으로 이동하거나 닫고 같은 카드에서 이어 볼 수 있다. MP4·WebM·MP3·WAV·OGG 등은 단말 코덱에 따라 재생한다. MOV·MKV는 서버가 변환한 MP4를 사용한다.
- 카메라 카드의 **실시간 보기**를 누르면 서버가 도구·계정·대상을 확인한다. 승인이 필요하면 90초 안에 결정한다. **자동 승인**은 이후 같은 도구에 적용되므로 사용 전에 범위를 확인한다. Runner 영상은 **실행 및 실시간 보기**에서도 열 수 있다.
- **영상 닫기**, 대화 전환, 앱 백그라운드 이동 시 시청을 중단한다. 영상 카드에서 시작한 작업은 서버에 취소를 요청한다. 이미 실행 중인 다른 도구의 영상만 보고 있었다면 해당 도구는 계속 실행된다. 앱에 돌아와도 영상을 자동 재생하지 않는다.

## 0.2.0 · 대화 복귀와 승인

- 대화 목록의 **Instant**로 돌아가거나 **일반대화**로 새 대화를 시작한다. 저장된 키로 로그인하는 동안 입력 양식은 숨긴다. 일시적인 연결 오류가 발생하면 저장된 키로 다시 시도할 수 있다.
- 승인 화면에서 계정·작업·대상·권한과 실행 결과 안내를 확인한다. **기술 정보**는 원문만 펼친다. 실행 중인 요청의 **재승인하고 계속**은 기존 계정을 변경된 도구에 다시 연결하고 남은 요청을 이어간다. 도구 실행 승인 설정은 유지한다.
- 만료된 요청의 **새 재승인 카드 열기**를 선택하면 90초 동안 확인할 수 있다. **연결만 재승인**으로 갱신한 뒤 기기 제어 등은 따로 요청해야 한다. 대화를 다시 열거나 앱으로 복귀해도 실행 결정을 자동 전송하지 않는다.
- 보안 입력에서 **임시 연결하고 계속**을 선택하면 대상별 임시 비밀값을 해당 대화에만 연결한다. 보관함에 계정을 만들지 않는다. 도구가 비밀값을 받을 때마다 확인한다. 원본이나 대화 기록을 삭제하면 임시 연결도 삭제된다.
- 답변이나 도구 결과의 **첨부 파일**을 누르면 목록만 열리고 닫힌다. 같은 이름은 순번으로 구분한다. 파일 용도는 도구가 제안한 값이며 저장 위치와 보관 기간에는 영향을 주지 않는다.

## 0.1.1 · 대화 파일

일반·Instant에서 문서·코드·오디오·압축 파일당 50 MiB, 한 메시지에 최대 10개까지 첨부합니다. 사진·영상의 합계는 4프레임입니다. 일반 결과 파일을 저장할 때는 스트리밍으로 전송합니다. 사진 미리보기 및 공유에는 별도 제한이 있습니다. 일반 대화를 명시적으로 종료하거나 세션·Instant 기록을 삭제하기 전에 필요한 파일을 내려받으세요.
