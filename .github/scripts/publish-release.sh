#!/usr/bin/env bash
set -euo pipefail
assets=()
if [[ "$APK_CHANGED" == true ]]; then
  : "${VERSION_NAME:?Missing Android version}" "${VERSION_CODE:?Missing Android version code}"
  tag="v$VERSION_NAME"
  if git rev-parse --verify "refs/tags/$tag" >/dev/null 2>&1; then
    tag="$tag-b$VERSION_CODE"
    if git rev-parse --verify "refs/tags/$tag" >/dev/null 2>&1; then
      tag="$tag-$GITHUB_RUN_NUMBER"
    fi
  fi
  title="$tag (Android)"
  if [[ "$SERVER_CHANGED" == true ]]; then title="$tag (Server + Android)"; fi
  dir="$RUNNER_TEMP/apk-release-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT"
  [[ -s "$dir/android-update.json" ]] || { echo "Missing Android manifest" >&2; exit 1; }
  assets+=("$dir/android-update.json")
  for apk in "$dir"/*.apk; do
    [[ -s "$apk" && -s "$apk.sha256" ]] || { echo "Missing APK or SHA-256" >&2; exit 1; }
    (cd "$dir" && shasum -a 256 "$(basename "$apk")" | cmp - "$apk.sha256")
    assets+=("$apk" "$apk.sha256")
  done
elif [[ "$WINDOWS_CHANGED" == true ]]; then
  tag="windows-v$WINDOWS_VERSION"
  title="Windows v$WINDOWS_VERSION"
  if [[ "$SERVER_CHANGED" == true ]]; then title="Server + $title"; fi
else
  date_kst="$(TZ=Asia/Seoul date +%Y.%m.%d)"
  tag="server-$date_kst-$GITHUB_RUN_NUMBER"
  title="Server $date_kst (#$GITHUB_RUN_NUMBER)"
fi

if [[ "$WINDOWS_CHANGED" == true ]]; then
  [[ "$WINDOWS_VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || exit 1
  if [[ "$APK_CHANGED" == true ]]; then title="$title + Windows v$WINDOWS_VERSION"; fi
  name="MaruiWindowsNative-Setup-$WINDOWS_VERSION.exe"
  dir="$RUNNER_TEMP/windows-release-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT"
  (
    cd "$dir"
    [[ -s "$name" ]]
    shasum -a 256 "$name" | cmp - "$name.sha256"
  )
  [[ -s "$dir/windows-update.json" ]] || { echo "Missing signed Windows manifest" >&2; exit 1; }
  assets+=("$dir/$name" "$dir/$name.sha256" "$dir/windows-update.json")
fi

# Bash 3.2 on the macOS runner treats an empty array as unset under nounset.
args=(--target "$GITHUB_SHA" --title "$title" --generate-notes)
if (( ${#assets[@]} )); then args+=("${assets[@]}"); fi
gh release create "$tag" "${args[@]}"
