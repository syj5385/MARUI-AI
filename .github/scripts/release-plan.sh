#!/usr/bin/env bash
set -euo pipefail

before=""
if [[ "$GITHUB_EVENT_NAME" == workflow_dispatch ]]; then
  server="$DEPLOY_SERVER"
  apk="$DEPLOY_APK"
  windows="$DEPLOY_WINDOWS"
  release="$CREATE_RELEASE"
else
  before="$BEFORE_SHA"
  if ! git cat-file -e "${before}^{commit}" 2>/dev/null; then
    before="$(git rev-parse --verify HEAD~1 2>/dev/null || true)"
  fi
  changes="$(mktemp)"
  trap 'rm -f "$changes"' EXIT
  if [[ -n "$before" ]]; then
    git diff --no-renames --name-only "$before" "$GITHUB_SHA" > "$changes"
  else
    git ls-tree -r --name-only HEAD > "$changes"
  fi
  server=false
  apk=false
  windows=false
  release=true
  while IFS= read -r file; do
    case "$file" in
      server/MaruiWindowsNative/src/*|server/MaruiWindowsNative/installer/*|server/MaruiWindowsNative/*.sln|server/MaruiWindowsNative/Directory.Build.*|server/MaruiWindowsNative/Directory.Packages.props|server/MaruiWindowsNative/global.json)
        windows=true ;;
      server/MaruiAndroidNative/app/src/test/*|server/MaruiAndroidNative/app/src/androidTest/*)
        ;;
      server/MaruiAndroidNative/app/*|server/MaruiAndroidNative/gradle/*|server/MaruiAndroidNative/*.gradle*|server/MaruiAndroidNative/gradle.properties|server/MaruiAndroidNative/gradlew)
        apk=true ;;
      server/app/*|server/antigravity/*|server/runtime/*|server/ops/*|server/scripts/*|server/docs/guideline/*|server/Dockerfile|server/compose*.yaml|server/requirements*.txt|server/codex.toml|server/update.md)
        server=true ;;
    esac
  done < "$changes"
fi

if [[ "$server" == false && "$apk" == false && "$windows" == false ]]; then
  release=false
fi
{
  echo "server=$server"
  echo "apk=$apk"
  echo "windows=$windows"
  echo "release=$release"
  echo "before=$before"
} | tee -a "$GITHUB_OUTPUT"
