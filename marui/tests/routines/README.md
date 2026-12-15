# 루틴 회귀 검사

프로젝트 루트에서 `./gradlew :app:assembleDebug` 후 `JSON_JAR=/path/to/json-20240303.jar sh tests/routines/run.sh`를 실행한다. JDK 17, Android SDK 35, Maven Central의 org.json:json:20240303을 사용한다. Kotlin 표준 라이브러리는 Gradle 캐시에서 읽으며 다른 버전을 쓸 경우 KOTLIN_STDLIB로 jar 위치를 지정한다.

컴파일된 앱의 실제 모델, AppPreferences, RoutineStore, RoutineTools, ScheduleManager, 백업 복원 코드를 호출한다. JVM에서만 쓰는 Android 대역으로 알람과 저장소를 격리한다. 앱에 포함되지 않으며 네트워크나 물리 기기 명령을 사용하지 않는다. 실제 OS 절전 동작, 사용자 화면, 언어 모델의 요청 해석은 검사 범위에 포함하지 않는다.
