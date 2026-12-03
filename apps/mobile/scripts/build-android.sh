#!/usr/bin/env bash
# Builds the Android debug APK inside Docker (no Android SDK or Java on the host):
# npm ci, cap sync, JVM unit tests (ShellRules), assembleDebug.
#   OUT=/path   — where to copy moloko-debug.apk and SHA256SUMS (default apps/mobile/build/out)
#   CHECK_ONLY=1 — unit tests only
set -euo pipefail

mobile="$(cd "$(dirname "$0")/.." && pwd)"
out="${OUT:-$mobile/build/out}"
image="moloko-mobile-android:dev"
mkdir -p "$mobile/build/gradle" "$mobile/build/npm"

docker build -q -t "$image" -f "$mobile/Dockerfile.android" "$mobile" >/dev/null

tasks="testDebugUnitTest"
if [ "${CHECK_ONLY:-0}" != "1" ]; then
  tasks="$tasks assembleDebug"
fi

# The debug signing key stays in build/android-home, so a new APK installs over the old one.
# Root inside the container (npm and Gradle want a passwd entry); files are handed back at the end.
docker run --rm \
  -e GRADLE_USER_HOME=/w/build/gradle \
  -e ANDROID_USER_HOME=/w/build/android-home \
  -e npm_config_cache=/w/build/npm \
  -e GRADLE_OPTS="-Dorg.gradle.daemon=false" \
  -v "$mobile":/w \
  -w /w \
  "$image" bash -c "
    trap 'chown -R $(id -u):$(id -g) /w' EXIT
    npm ci --no-audit --no-fund >/dev/null
    npx cap sync android
    cd android && ./gradlew --no-daemon --console=plain $tasks"

if [ "${CHECK_ONLY:-0}" != "1" ]; then
  mkdir -p "$out"
  cp "$mobile/android/app/build/outputs/apk/debug/app-debug.apk" "$out/moloko-debug.apk"
  (cd "$out" && sha256sum moloko-debug.apk > SHA256SUMS)
  ls -lh "$out"
  cat "$out/SHA256SUMS"
fi
