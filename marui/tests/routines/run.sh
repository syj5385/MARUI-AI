#!/bin/sh
# Run after :app:assembleDebug with a JDK, android.jar, org.json and Kotlin stdlib.
set -eu
cd "$(dirname "$0")/../.."
classes=app/build/intermediates/built_in_kotlinc/debug/compileDebugKotlin/classes
sdk=${ANDROID_SDK_ROOT:-${ANDROID_HOME:-/opt/android-sdk}}
stdlib=${KOTLIN_STDLIB:-$(find "${GRADLE_USER_HOME:-$HOME/.gradle}/caches/modules-2/files-2.1/org.jetbrains.kotlin/kotlin-stdlib/2.3.20" -name 'kotlin-stdlib-2.3.20.jar' | head -1)}
out=$(mktemp -d)
cp="$out:$classes:${JSON_JAR:-json.jar}:$sdk/platforms/android-35/android.jar:$stdlib"
javac -cp "$cp" -d "$out" tests/routines/*.java
java -cp "$cp" CheckEdit
java -cp "$cp" CheckRoutines
