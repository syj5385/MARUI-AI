#!/usr/bin/env bash
set -euo pipefail

# Build, sign, verify certificate fingerprint, and publish MaruiAndroidNative
# release APK to the running Gateway container (/state/gateway/android-releases).

REPO_DIR="${MARUI_REPO_DIR:-$HOME/Desktop/LLMServer-production}"
SERVER_DIR="${MARUI_SERVER_DIR:-$REPO_DIR/server}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ANDROID_DIR="${MARUI_ANDROID_DIR:-$SERVER_DIR/MaruiAndroidNative}"
GATEWAY_CONTAINER="${MARUI_GATEWAY_CONTAINER:-llm-gateway-gateway-1}"
EXPECTED_CERT_SHA256="14c291a0af307ef73dcd3a9f59b75b02dc14f4d04f3225e5301f82d9626493bf"

# Preserve explicit non-empty environment overrides (e.g. GitHub Secrets)
_OVR_KS_PATH="${MARUI_KEYSTORE_PATH:-}"
_OVR_KS_PASS="${MARUI_KEYSTORE_PASSWORD:-}"
_OVR_KEY_ALIAS="${MARUI_KEY_ALIAS:-}"
_OVR_KEY_PASS="${MARUI_KEY_PASSWORD:-}"
_OVR_GS_JSON="${MARUI_GOOGLE_SERVICES_JSON:-}"

# Load optional host-local config (keystore path, passwords, google-services.json path, etc.)
DEPLOY_ENV_FILE="${MARUI_DEPLOY_ENV:-$HOME/.config/marui-deploy.env}"
if [[ -f "$DEPLOY_ENV_FILE" ]]; then
  # shellcheck disable=SC1090
  source "$DEPLOY_ENV_FILE"
fi

[[ -n "$_OVR_KS_PATH" ]] && MARUI_KEYSTORE_PATH="$_OVR_KS_PATH"
[[ -n "$_OVR_KS_PASS" ]] && MARUI_KEYSTORE_PASSWORD="$_OVR_KS_PASS"
[[ -n "$_OVR_KEY_ALIAS" ]] && MARUI_KEY_ALIAS="$_OVR_KEY_ALIAS"
[[ -n "$_OVR_KEY_PASS" ]] && MARUI_KEY_PASSWORD="$_OVR_KEY_PASS"
[[ -n "$_OVR_GS_JSON" ]] && MARUI_GOOGLE_SERVICES_JSON="$_OVR_GS_JSON"
if [[ -n "${MARUI_CI_DOCKER_CONFIG:-}" ]]; then
  export DOCKER_CONFIG="$MARUI_CI_DOCKER_CONFIG" DOCKER_HOST="$MARUI_CI_DOCKER_HOST"
  unset DOCKER_CONTEXT
fi

# Ensure macOS/Homebrew/Docker tools are on PATH
export PATH="/opt/homebrew/bin:/usr/local/bin:/Applications/Docker.app/Contents/Resources/bin:$PATH"

# Resolve JAVA_HOME (JDK 17) on macOS if not explicitly set
if [[ -z "${JAVA_HOME:-}" ]] && [[ -x /usr/libexec/java_home ]]; then
  JAVA_HOME="$(/usr/libexec/java_home -v 17 2>/dev/null || /usr/libexec/java_home 2>/dev/null || true)"
  export JAVA_HOME
fi

# Resolve Android SDK on macOS if not explicitly set
if [[ -z "${ANDROID_HOME:-}" ]]; then
  if [[ -n "${ANDROID_SDK_ROOT:-}" ]]; then
    export ANDROID_HOME="$ANDROID_SDK_ROOT"
  elif [[ -d "$HOME/Library/Android/sdk" ]]; then
    export ANDROID_HOME="$HOME/Library/Android/sdk"
  fi
fi
export ANDROID_SDK_ROOT="${ANDROID_SDK_ROOT:-${ANDROID_HOME:-}}"

log() {
  printf '[build-apk] %s\n' "$*"
}

die() {
  printf '[build-apk] ERROR: %s\n' "$*" >&2
  exit 1
}

usage() {
  cat <<'EOF'
Usage: build_and_publish_apk.sh [options]

Options:
  --notes TEXT           Release notes string shown in the in-app update dialog.
  --notes-file PATH      File containing UTF-8 release notes.
  --output-dir PATH      Directory to copy the signed APK and .sha256 file into.
  --optional             Set force_update to false while retaining the minimum supported version.
  --skip-tests           Skip :app:testDebugUnitTest before assembling release.
  --skip-publish         Build, sign, and verify only (do not publish to gateway container).
  -h, --help             Show this help message.

Environment / ~/.config/marui-deploy.env:
  MARUI_KEYSTORE_PATH         Path to the release .jks/.keystore file (required for signing).
  MARUI_KEYSTORE_PASSWORD     Keystore password (required for signing).
  MARUI_KEY_ALIAS             Key alias inside keystore (required for signing).
  MARUI_KEY_PASSWORD          Key password (defaults to MARUI_KEYSTORE_PASSWORD).
  MARUI_GOOGLE_SERVICES_JSON  Optional path to google-services.json if not already in app/.
  MARUI_ANDROID_BUILDER_IMAGE  Optional Linux SDK image for a Docker-based build.
  MARUI_KEYSTORE_PASSWORD_FILE  Password file for Docker builds (defaults to ~/.android/marui-release/signing-password).
EOF
}

NOTES=""
NOTES_FILE=""
OUTPUT_DIR=""
OPTIONAL_FLAG=""
SKIP_TESTS="0"
SKIP_PUBLISH="0"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --notes)
      NOTES="${2:-}"
      shift 2
      ;;
    --notes-file)
      NOTES_FILE="${2:-}"
      shift 2
      ;;
    --output-dir)
      OUTPUT_DIR="${2:-}"
      shift 2
      ;;
    --optional)
      OPTIONAL_FLAG="--optional"
      shift
      ;;
    --skip-tests)
      SKIP_TESTS="1"
      shift
      ;;
    --skip-publish)
      SKIP_PUBLISH="1"
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      die "Unknown argument: $1"
      ;;
  esac
done

[[ -d "$ANDROID_DIR" ]] || die "Android project directory not found: $ANDROID_DIR"
GRADLE_FILE="$ANDROID_DIR/app/build.gradle.kts"
VERSION_CODE="$(sed -nE 's/^[[:space:]]*versionCode[[:space:]]*=[[:space:]]*([0-9]+).*/\1/p' "$GRADLE_FILE")"
VERSION_NAME="$(sed -nE 's/^[[:space:]]*versionName[[:space:]]*=[[:space:]]*"([^"]+)".*/\1/p' "$GRADLE_FILE")"
if [[ "$SKIP_PUBLISH" != "1" ]]; then
  resolved_version="$(python3 "$SCRIPT_DIR/publish_android_apk.py" --container "$GATEWAY_CONTAINER" \
    --next-release-version --version-code "$VERSION_CODE" --version-name "$VERSION_NAME")"
  read -r VERSION_CODE VERSION_NAME <<< "$resolved_version"
elif [[ -n "${MARUI_APK_BUILD_VERSION_CODE:-}" || -n "${MARUI_APK_BUILD_VERSION_NAME:-}" ]]; then
  VERSION_CODE="${MARUI_APK_BUILD_VERSION_CODE:-}"
  VERSION_NAME="${MARUI_APK_BUILD_VERSION_NAME:-}"
fi
[[ "$VERSION_CODE" =~ ^[0-9]+$ && "$VERSION_NAME" =~ ^[A-Za-z0-9._+-]+$ ]] || die "Invalid APK build version."

# A Mac deployment can use the installed Linux Android SDK image.
if [[ -n "${MARUI_ANDROID_BUILDER_IMAGE:-}" ]]; then
  command -v docker >/dev/null 2>&1 || die "docker command not found."
  KEYSTORE_PATH="${MARUI_KEYSTORE_PATH:-$HOME/.android/marui-release/marui-release.p12}"
  PASSWORD_FILE="${MARUI_KEYSTORE_PASSWORD_FILE:-$HOME/.android/marui-release/signing-password}"
  KEY_ALIAS="${MARUI_KEY_ALIAS:-marui-release}"
  [[ -s "$KEYSTORE_PATH" ]] || die "Release keystore not found: $KEYSTORE_PATH"
  [[ -n "${MARUI_KEYSTORE_PASSWORD:-}" || -s "$PASSWORD_FILE" ]] || die "Release signing password is missing."
  WORK_DIR="$(mktemp -d /private/tmp/marui-android.XXXXXX)"
  trap 'rm -rf "$WORK_DIR"' EXIT
  mkdir "$WORK_DIR/output"
  mounts=(
    --mount "type=bind,src=$ANDROID_DIR,dst=/src,readonly"
    --mount "type=bind,src=$WORK_DIR/output,dst=/out"
    --mount "type=bind,src=$KEYSTORE_PATH,dst=/run/marui-keystore,readonly"
    --mount "type=bind,src=$SCRIPT_DIR/build_and_publish_apk.sh,dst=/build-apk.sh,readonly"
    --mount "type=volume,src=${MARUI_ANDROID_GRADLE_VOLUME:-llm-gateway-android-gradle},dst=/root/.gradle"
  )
  if [[ -n "${MARUI_KEYSTORE_PASSWORD:-}" ]]; then
    export MARUI_KEYSTORE_PASSWORD
  else
    mounts+=(--mount "type=bind,src=$PASSWORD_FILE,dst=/run/marui-signing-password,readonly")
  fi
  if [[ -n "${MARUI_GOOGLE_SERVICES_JSON:-}" ]]; then
    [[ -s "$MARUI_GOOGLE_SERVICES_JSON" ]] || die "Firebase configuration not found: $MARUI_GOOGLE_SERVICES_JSON"
    mounts+=(--mount "type=bind,src=$MARUI_GOOGLE_SERVICES_JSON,dst=/run/marui-google-services.json,readonly")
  fi

  log "Building and signing with $MARUI_ANDROID_BUILDER_IMAGE..."
  docker run --rm "${mounts[@]}" \
    -e MARUI_KEYSTORE_PASSWORD -e MARUI_KEY_PASSWORD -e "MARUI_KEY_ALIAS=$KEY_ALIAS" \
    -e "MARUI_APK_BUILD_VERSION_CODE=$VERSION_CODE" -e "MARUI_APK_BUILD_VERSION_NAME=$VERSION_NAME" \
    -e "MARUI_SKIP_TESTS=$SKIP_TESTS" "$MARUI_ANDROID_BUILDER_IMAGE" bash -euo pipefail -c '
      mkdir /work
      tar -C /src --exclude=./.gradle --exclude=./app/build --exclude=./build --exclude=./local.properties -cf - . |
        tar -C /work -xf -
      export MARUI_ANDROID_DIR=/work MARUI_KEYSTORE_PATH=/run/marui-keystore
      if [[ -s /run/marui-signing-password ]]; then
        export MARUI_KEYSTORE_PASSWORD="$(cat /run/marui-signing-password)"
      fi
      if [[ -s /run/marui-google-services.json ]]; then
        export MARUI_GOOGLE_SERVICES_JSON=/run/marui-google-services.json
      fi
      args=(--skip-publish --output-dir /out)
      if [[ "$MARUI_SKIP_TESTS" == 1 ]]; then args+=(--skip-tests); fi
      bash /build-apk.sh "${args[@]}"
    '
  apks=("$WORK_DIR/output/"*.apk)
  [[ ${#apks[@]} -eq 1 && -s "${apks[0]}" ]] || die "Expected one signed release APK."
  SIGNED_APK="${apks[0]}"
else
[[ -n "${ANDROID_HOME:-}" && -d "$ANDROID_HOME" ]] || die "ANDROID_HOME is not set or does not exist."

# Locate Android build-tools (prefer 35.0.0, fallback to latest available)
BUILD_TOOLS_DIR=""
if [[ -d "$ANDROID_HOME/build-tools/35.0.0" ]]; then
  BUILD_TOOLS_DIR="$ANDROID_HOME/build-tools/35.0.0"
else
  BUILD_TOOLS_DIR="$(find "$ANDROID_HOME/build-tools" -mindepth 1 -maxdepth 1 -type d | sort -V | tail -n 1)"
fi
[[ -n "$BUILD_TOOLS_DIR" && -d "$BUILD_TOOLS_DIR" ]] || die "Android build-tools not found under $ANDROID_HOME/build-tools"

APKSIGNER="$BUILD_TOOLS_DIR/apksigner"
ZIPALIGN="$BUILD_TOOLS_DIR/zipalign"
[[ -x "$APKSIGNER" ]] || die "apksigner not found at $APKSIGNER"
[[ -x "$ZIPALIGN" ]] || die "zipalign not found at $ZIPALIGN"

log "Building MaruiAndroidNative v${VERSION_NAME} (versionCode=${VERSION_CODE})"

# Ensure google-services.json is present if configured externally
TARGET_GS="$ANDROID_DIR/app/google-services.json"
if [[ ! -f "$TARGET_GS" && -n "${MARUI_GOOGLE_SERVICES_JSON:-}" && -f "$MARUI_GOOGLE_SERVICES_JSON" ]]; then
  log "Copying google-services.json from $MARUI_GOOGLE_SERVICES_JSON"
  cp "$MARUI_GOOGLE_SERVICES_JSON" "$TARGET_GS"
fi

# Validate signing credentials before running Gradle build
KEYSTORE_PATH="${MARUI_KEYSTORE_PATH:-${ANDROID_KEYSTORE_PATH:-}}"
KEYSTORE_PASSWORD="${MARUI_KEYSTORE_PASSWORD:-${ANDROID_KEYSTORE_PASSWORD:-}}"
KEY_ALIAS="${MARUI_KEY_ALIAS:-${ANDROID_KEY_ALIAS:-}}"
KEY_PASSWORD="${MARUI_KEY_PASSWORD:-${ANDROID_KEY_PASSWORD:-$KEYSTORE_PASSWORD}}"

[[ -n "$KEYSTORE_PATH" && -f "$KEYSTORE_PATH" ]] || die "Release keystore not found. Set MARUI_KEYSTORE_PATH in $DEPLOY_ENV_FILE or environment."
[[ -n "$KEYSTORE_PASSWORD" ]] || die "MARUI_KEYSTORE_PASSWORD is not set."
[[ -n "$KEY_ALIAS" ]] || die "MARUI_KEY_ALIAS is not set."

# Build release APK (and run unit tests unless skipped)
cd "$ANDROID_DIR"
GRADLE_ARGS=("--no-daemon" "-PmaruiReleaseVersionCode=$VERSION_CODE" "-PmaruiReleaseVersionName=$VERSION_NAME")
if [[ "$SKIP_TESTS" != "1" ]]; then
  log "Running Gradle unit tests and release build..."
  ./gradlew "${GRADLE_ARGS[@]}" :app:testDebugUnitTest :app:assembleRelease
else
  log "Running Gradle release build (skipping unit tests)..."
  ./gradlew "${GRADLE_ARGS[@]}" :app:assembleRelease
fi

RELEASE_OUT_DIR="$ANDROID_DIR/app/build/outputs/apk/release"
RAW_APK=""
if [[ -f "$RELEASE_OUT_DIR/app-release-unsigned.apk" ]]; then
  RAW_APK="$RELEASE_OUT_DIR/app-release-unsigned.apk"
elif [[ -f "$RELEASE_OUT_DIR/app-release.apk" ]]; then
  RAW_APK="$RELEASE_OUT_DIR/app-release.apk"
else
  die "Release APK not found in $RELEASE_OUT_DIR"
fi

APK_BADGING="$("$BUILD_TOOLS_DIR/aapt2" dump badging "$RAW_APK")"
EXPECTED_PACKAGE="package: name='kr.marui.chat.nativeapp' versionCode='$VERSION_CODE' versionName='$VERSION_NAME'"
[[ "$APK_BADGING" == "$EXPECTED_PACKAGE "* || "$APK_BADGING" == "$EXPECTED_PACKAGE"$'\n'* ]] \
  || die "The built APK does not contain the expected package and version."

WORK_DIR="$(mktemp -d)"
trap 'rm -rf "$WORK_DIR"' EXIT

ALIGNED_APK="$WORK_DIR/app-release-aligned.apk"
SIGNED_APK="$WORK_DIR/marui-native-${VERSION_NAME}-${VERSION_CODE}.apk"

log "Aligning APK..."
"$ZIPALIGN" -f -p 4 "$RAW_APK" "$ALIGNED_APK"

log "Signing APK with alias '$KEY_ALIAS'..."
MARUI_SIGN_KS_PASS="$KEYSTORE_PASSWORD" \
MARUI_SIGN_KEY_PASS="$KEY_PASSWORD" \
  "$APKSIGNER" sign \
    --ks "$KEYSTORE_PATH" \
    --ks-pass "env:MARUI_SIGN_KS_PASS" \
    --ks-key-alias "$KEY_ALIAS" \
    --key-pass "env:MARUI_SIGN_KEY_PASS" \
    --out "$SIGNED_APK" \
    "$ALIGNED_APK"

# Verify signature and exact certificate SHA-256 fingerprint (AGENTS.md policy)
log "Verifying APK signature and SHA-256 certificate fingerprint..."
VERIFY_OUTPUT="$("$APKSIGNER" verify --print-certs "$SIGNED_APK")"
printf '%s\n' "$VERIFY_OUTPUT"

ACTUAL_SHA256="$(printf '%s\n' "$VERIFY_OUTPUT" | sed -nE 's/.*certificate SHA-256 digest:[[:space:]]*([0-9a-fA-F]{64}).*/\1/p' | head -n 1 | tr '[:upper:]' '[:lower:]')"
EXPECTED_LOWER="$(printf '%s' "$EXPECTED_CERT_SHA256" | tr '[:upper:]' '[:lower:]')"

if [[ -z "$ACTUAL_SHA256" || "$ACTUAL_SHA256" != "$EXPECTED_LOWER" ]]; then
  die "Certificate SHA-256 mismatch! Expected: $EXPECTED_LOWER, Actual: ${ACTUAL_SHA256:-<none>}. Aborting publish."
fi
log "Certificate SHA-256 verified: $ACTUAL_SHA256"
fi

# Copy signed APK + checksum to requested output dir (e.g. for GitHub Release upload)
if [[ -n "$OUTPUT_DIR" ]]; then
  mkdir -p "$OUTPUT_DIR"
  APK_BASENAME="$(basename "$SIGNED_APK")"
  cp "$SIGNED_APK" "$OUTPUT_DIR/$APK_BASENAME"
  (
    cd "$OUTPUT_DIR"
    if command -v sha256sum >/dev/null 2>&1; then
      sha256sum "$APK_BASENAME"
    else
      shasum -a 256 "$APK_BASENAME"
    fi > "${APK_BASENAME}.sha256"
  )
  log "Saved release artifacts to $OUTPUT_DIR/$APK_BASENAME"
fi

# Publish into running Gateway container
if [[ "$SKIP_PUBLISH" != "1" ]]; then
  log "Publishing APK into container $GATEWAY_CONTAINER..."
  PUBLISH_CMD=(
    python3 "$SCRIPT_DIR/publish_android_apk.py"
    "$SIGNED_APK"
    --version-code "$VERSION_CODE"
    --version-name "$VERSION_NAME"
    --container "$GATEWAY_CONTAINER"
    --automated-release
  )
  if [[ -n "$OPTIONAL_FLAG" ]]; then
    PUBLISH_CMD+=("$OPTIONAL_FLAG")
  fi
  if [[ -n "$NOTES_FILE" && -f "$NOTES_FILE" ]]; then
    PUBLISH_CMD+=(--notes-file "$NOTES_FILE")
  elif [[ -n "$NOTES" ]]; then
    PUBLISH_CMD+=(--notes "$NOTES")
  fi
  if [[ -n "$OUTPUT_DIR" ]]; then
    PUBLISH_CMD+=(--manifest-out "$OUTPUT_DIR/android-update.json")
  fi
  "${PUBLISH_CMD[@]}"
  if [[ -n "${GITHUB_OUTPUT:-}" ]]; then
    printf 'version_code=%s\nversion_name=%s\n' "$VERSION_CODE" "$VERSION_NAME" >> "$GITHUB_OUTPUT"
  fi
  log "APK build and publish completed successfully."
else
  log "APK build verification completed successfully."
fi
