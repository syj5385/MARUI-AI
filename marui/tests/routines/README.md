# 루틴 회귀 검사

프로젝트 루트에서 `./gradlew :app:assembleDebug` 후 `JSON_JAR=/path/to/json-20240303.jar sh tests/routines/run.sh`를 실행한다. JDK 17, Android SDK 35, Maven Central의 org.json:json:20240303을 사용한다. Kotlin 표준 라이브러리는 Gradle 캐시에서 읽으며 다른 버전을 쓸 경우 KOTLIN_STDLIB로 jar 위치를 지정한다.

컴파일된 앱의 실제 모델, AppPreferences, RoutineStore, RoutineTools, ScheduleManager, 백업 복원 코드를 호출한다. JVM에서만 쓰는 Android 대역으로 알람과 저장소를 격리한다. 앱에 포함되지 않으며 네트워크나 물리 기기 명령을 사용하지 않는다. 실제 OS 절전 동작, 사용자 화면, 언어 모델의 요청 해석은 검사 범위에 포함하지 않는다.

## 초 단위 제어

CheckTimedPower.kt를 앱의 도구·기기·루틴 소스와 같은 Kotlin 모듈에서 JVM 대상으로 컴파일한다. Android 대역은 이 폴더의 Java 파일을 사용한다. Kotlin 표준 라이브러리, kotlinx-coroutines-core, org.json, OkHttp와 Okio가 필요하다. 클래스패스에서 대역과 org.json을 android.jar보다 먼저 두고 com.home.edjooyyjunmarui.ai.CheckTimedPowerKt를 실행한다. 가짜 기기의 5초 제어, 상태 반영 지연, 응답 유실, 취소와 잘못된 인자를 검사한다.

## 분 단위 자동 꺼짐

CheckAutoOff.kt도 CheckTimedPower.kt와 같은 모듈에서 컴파일하고 com.home.edjooyyjunmarui.ai.CheckAutoOffKt를 실행한다. OkHttp 인터셉터로 기기 목록과 켜기 응답을 제공하고 가짜 스위치로 종료 시각을 앞당겨 검사한다. 도구 호출 중복, 알람 등록 거부와 부정확한 알람, 시간 변경·취소, 과거 ID 무효화, 이전 앱 타이머, 재등록, 중복 전달, 응답 유실, 미연결, 상태 확인 실패를 포함한다. 실제 Android 백그라운드 서비스와 물리 기기 실행은 별도 확인이 필요하다.
