# GitHub Actions 자동 배포 · APK 발행 · Release 가이드

`main` 브랜치에 Pull Request가 머지되면 `macmini` self-hosted runner에서 변경된 영역만 자동으로 배포하고 GitHub Release를 생성합니다.

## 워크플로우 구성

| 워크플로우 | 트리거 | 실행 환경 | 역할 |
| --- | --- | --- | --- |
| `.github/workflows/pr-check.yml` | `pull_request` → `main` | `ubuntu-latest` | 서버 Python/스크립트 구문 검증, Android 단위 테스트·디버그 빌드·린트 |
| `.github/workflows/deploy.yml` | `push` → `main`, 수동(`workflow_dispatch`) | `self-hosted, macOS, X64` (`macmini`) | 서버 Docker Compose 배포, 조건부 Android 릴리스 APK 빌드·서명·배포, GitHub Release 자동 생성 |

## 1회 초기 설정 (`macmini` 호스트)

### 1. 호스트 배포 설정 파일 작성 (`~/.config/marui-deploy.env`)

`macmini`에서 러너를 실행하는 사용자 계정 홈 디렉터리에 아래 파일을 만들고 권한을 `600`으로 제한합니다.

```bash
mkdir -p ~/.config
cat <<'EOF' > ~/.config/marui-deploy.env
# 운영 서버 저장소 및 Compose 구성 (기본값과 같으면 생략 가능)
MARUI_REPO_DIR="$HOME/Desktop/LLMServer"
MARUI_COMPOSE_FILES="-f compose.yaml -f compose.antigravity.yaml -f compose.fcm.yaml"

# MaruiAndroidNative 릴리스 서명 키 설정
MARUI_KEYSTORE_PATH="/path/to/marui-release.jks"
MARUI_KEY_ALIAS="marui"
MARUI_KEYSTORE_PASSWORD="여기에_키스토어_비밀번호"
MARUI_KEY_PASSWORD="여기에_키_비밀번호"

# app/google-services.json이 운영 폴더에 이미 있다면 생략 가능
# MARUI_GOOGLE_SERVICES_JSON="/path/to/google-services.json"
EOF
chmod 600 ~/.config/marui-deploy.env
```

> 비밀번호를 `macmini` 로컬 파일 대신 GitHub Repository Secrets(`MARUI_KEYSTORE_PASSWORD`, `MARUI_KEY_ALIAS`, `MARUI_KEY_PASSWORD`, `MARUI_KEYSTORE_PATH`)에 등록해 두어도 됩니다. Secrets 값이 비어 있지 않으면 로컬 파일보다 우선 적용됩니다.

### 2. 필수 도구 확인 (`macmini`)

- `docker` / `docker compose` (Docker Desktop 실행 중)
- `gh` CLI (`brew install gh` — GitHub Release 생성에 사용, 토큰은 워크플로우 `GITHUB_TOKEN` 자동 사용)
- Android 앱 빌드 시: JDK 17 + Android SDK (`$HOME/Library/Android/sdk`, Build Tools `35.0.0`의 `zipalign`·`apksigner`)
- `~/Desktop/LLMServer`는 `main` 브랜치에 체크아웃되어 있고 로컬 미커밋 수정이 없어야 `git pull --ff-only`가 정상 동작합니다. (`.env`, `compose.yaml`, `.private/fcm-service-account.json`, `Caddyfile` 등 `.gitignore`된 운영 파일은 그대로 유지됩니다.)

## 동작 방식

### 서버 배포 (`server/scripts/deploy_server.sh`)

- `server/app/**`, `server/antigravity/**`, `server/runtime/**`, `server/ops/**`, `server/scripts/**`, `server/Dockerfile`, `server/compose*.yaml`, `server/requirements*.txt`, `server/update.md` 등이 변경되면 실행됩니다.
- 변경된 파일에 따라 필요한 서비스(`gateway`, `runner-controller`, `codex`, `claude`, `antigravity`, `runner-image`, `tool-image`)만 선별해 빌드·재기동합니다.
- 빌드 전 `python3 ops/retain_images.py --save-current`로 롤백 태그를 확보하고, 컨테이너 헬스체크 및 `/health` 확인을 통과한 뒤에만 `python3 ops/retain_images.py --apply --keep 1 --prune-cache 8GB`로 이전 이미지와 캐시를 정리합니다.

### Android APK 빌드 및 서버 배포 (`server/scripts/build_and_publish_apk.sh`)

- `server/MaruiAndroidNative/app/**`, `gradle/**`, `*.gradle*`, `gradle.properties`가 변경된 PR이 머지될 때만 실행됩니다. (문서/스크린샷 변경만으로는 실행되지 않습니다.)
- PR 작성 시 `server/MaruiAndroidNative/app/build.gradle.kts`의 `versionCode`와 `versionName`을 올려서 머지합니다.
- `:app:testDebugUnitTest` → `:app:assembleRelease` → `zipalign` → `apksigner sign` 순서로 진행합니다.
- `apksigner verify --print-certs`로 인증서 SHA-256 지문이 기준 지문(`14c291a0af307ef73dcd3a9f59b75b02dc14f4d04f3225e5301f82d9626493bf`)과 일치하는지 검증하며, 불일치 시 배포를 즉시 중단합니다.
- 검증 통과 후 `server/scripts/publish_android_apk.py --container llm-gateway-gateway-1`로 Gateway 컨테이너의 `/state/gateway/android-releases`에 배포하고 `/v1/android/update` 응답을 검증합니다.

### GitHub Release 자동 생성

- 배포 성공 시 `gh release create --generate-notes`로 자동 생성합니다.
  - **APK 포함 배포**: `v<versionName>` 태그 생성 (중복 시 `v<versionName>-b<versionCode>`), 서명된 `.apk`와 `.sha256` 파일을 Release Assets에 첨부합니다.
  - **서버 전용 배포**: `server-<YYYY.MM.DD>-<run_number>` 태그로 생성합니다.

## 수동 배포 (`workflow_dispatch`)

GitHub → **Actions** → **Deploy Server, Build APK & Release** → **Run workflow**에서 서버 배포 여부, APK 빌드/배포 여부, 특정 서비스 지정(`gateway`, `gateway runner-controller` 등), 커스텀 업데이트 노트를 직접 지정해 실행할 수 있습니다.
