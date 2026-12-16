# Marui 인공지능 Android

Android Studio에서 **Open**을 선택한 뒤 이 폴더(`~/Desktop/LLMServer/MaruiAndroid`)를 엽니다. Java 17, Android SDK 35, Android Gradle Plugin 8.7.3을 사용하고 Android 8.0(API 26) 이상을 지원합니다. Gradle Sync 후 `app` 구성을 실행합니다.

## 화면 수정

| 파일 | 수정할 화면 |
| --- | --- |
| `app/src/main/res/layout/activity_main.xml` | 세로 `LinearLayout`에 로그인 화면, WebView, 로그인 화면으로 돌아가는 버튼의 배치를 정의합니다. |
| `app/src/main/res/layout/view_login.xml` | Gateway 키 입력, 연결 및 키 발급 버튼을 수정합니다. 작은 화면에서 스크롤되도록 `ScrollView` 안에 세로 `LinearLayout`을 배치했습니다. |
| `app/src/main/res/values/` | 화면 문구, 색상, 버튼 스타일을 수정합니다. |
| `app/src/main/java/local/llmgateway/test/MainActivity.java` | XML에 정의한 뷰의 클릭 처리, 자동 로그인, WebView와 Android 파일 선택·저장·공유 동작을 수정합니다. |

대화와 키 발급 페이지는 서버가 제공하며, 앱에서는 WebView로 표시합니다. 대화 화면 자체는 `~/Desktop/LLMServer/server/app/chat_web/`의 `index.html`, `style.css`, `app.js`에서 수정합니다. 키 발급 페이지는 같은 서버 프로젝트의 `app/key_web/`에 있습니다.

## 연결 및 빌드

앱은 `https://58.232.206.129:5447`에 연결합니다. 서버 주소는 `GatewayClient.java`에서 설정하고, HTTPS 인증서 신뢰 설정은 `app/src/main/res/xml/network_security_config.xml`에서 관리합니다. 공개 Caddy 루트 인증서는 `app/src/main/res/raw/`에 있습니다.

첫 실행에서 Gateway 키를 입력합니다. 키가 없으면 **키 발급**을 누르고 발급한 키를 가져옵니다. 등록한 키는 이 기기에 암호화해 저장하며, 이후 실행에서는 자동 로그인합니다.

```sh
./gradlew :app:assembleDebug
```

APK가 필요하면 위 명령으로 `app/build/outputs/apk/debug/app-debug.apk`를 생성할 수 있습니다. 기존 설치 위에 업데이트하려면 APK의 패키지 이름과 서명이 일치해야 합니다. 이 프로젝트에는 서명용 개인 키가 들어 있지 않습니다.

## 2.6 예약·AI 알림

설정 → 예약 및 자동 메시지 → 알림 및 실행 → 이 기기에서 앱 알림 설정 → 켜기를 선택하고 Android 알림 권한을 허용합니다. 같은 메뉴에서 끌 수 있습니다. 웹 푸시와 별개이며, 같은 Gateway 키의 예약과 Instant 자율 발화 알림을 받습니다. 알림을 누르면 해당 대화가 열립니다.

기기에서 알림을 켜면 상태 표시줄에 수신 상태가 나타납니다. 앱은 약 20초마다 서버를 확인합니다. 네트워크 장애와 절전 상태에서는 지연될 수 있으며, 연결 복구 시 최근 1시간 이내의 알림만 가져옵니다. 강제 종료나 재부팅 후에는 앱을 다시 여세요. 로그아웃하면 이 기기의 알림이 꺼집니다.

## 2.7 스킬 가져오기

설정 → 스킬 관리에서 목록 옆 +를 눌러 새 스킬 작성 또는 파일에서 가져오기를 선택합니다. ZIP 및 폴더 선택기는 다운로드 폴더에서 시작하도록 요청합니다. 파일을 확인한 후 설치하면 현재 Gateway 키에서 사용할 수 있습니다.

2.8에서는 웹 대화의 테마에 맞춰 상태바와 내비게이션 바의 배경과 아이콘이 전환됩니다. 시스템 설정의 기본 색상은 라이트 모노 스톤과 다크 로즈우드 엠버입니다.

## 2.9 대화 미리보기

PNG·GIF는 원본으로 표시하고 HEIC·HEIF는 JPEG, MOV·MKV는 MP4 미리보기를 만들어 표시합니다. 첨부 링크에서는 원본을 받을 수 있습니다. 유튜브 영상 링크 아래의 채팅에서 재생을 누르면 공식 플레이어가 열립니다. Android 앱에서는 2.9부터 지원합니다.

## 2.10 사진 첨부

대화에서 사진 첨부 버튼을 누르면 Android 사진 선택기에서 사진과 동영상을 여러 개 고를 수 있습니다. 사진 선택기가 없는 기기에서는 설치된 앱으로 선택합니다.

## 2.11 첨부 사진 보기

답변에 파일로 첨부된 사진도 그림을 누르면 전체화면에서 원본을 저장하거나 공유할 수 있습니다. Android에서 첨부 사진 공유는 앱 2.11부터 지원합니다.

## 2.12 Runner 파일과 스킬 폴더

폴더의 원본 바이트를 Base64로 전달합니다. Runner 파일 다운로드는 현재 로그인과 짧은 유효기간의 다운로드 번호를 함께 확인하며 기존 16 MiB 한도를 적용합니다.
