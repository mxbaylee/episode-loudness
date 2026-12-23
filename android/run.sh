#!/usr/bin/env bash
# Benchmark only the extracted processor on a selected Android 14+ target.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${ANDROID_HOME:?Set ANDROID_HOME to an SDK with platform 36 and build-tools 36.0.0}"
sdk="$ANDROID_HOME/platforms/android-36/android.jar"
out=$(mktemp -d)
remote=""
cleanup() {
  if [[ "$remote" == /data/local/tmp/level-check.* ]]; then
    adb shell rm -f "$remote/engine.jar"
    adb shell rmdir "$remote"
  fi
  rm -r "$out"
}
trap cleanup EXIT
mkdir "$out/classes"
javac --release 17 -cp "$sdk" -d "$out/classes" src/*.java android/Cost.java
"$ANDROID_HOME/build-tools/36.0.0/d8" --min-api 34 --lib "$sdk" \
  --output "$out/engine.jar" "$out"/classes/*.class
if [[ "${1:-}" == --compile-only ]]; then exit 0; fi
export PATH="$ANDROID_HOME/platform-tools:$PATH"
api=$(adb shell getprop ro.build.version.sdk | tr -d '\r')
[[ "$api" -ge 34 ]] || { echo 'Android API 34+ required' >&2; exit 1; }
remote=$(adb shell mktemp -d /data/local/tmp/level-check.XXXXXXXX | tr -d '\r')
[[ "$remote" == /data/local/tmp/level-check.* ]] || exit 1
adb push "$out/engine.jar" "$remote/engine.jar" >&2
adb shell chmod 0444 "$remote/engine.jar"
for prop in ro.product.model ro.build.version.release ro.product.cpu.abi; do
  adb shell getprop "$prop" >&2
done
echo 'kind,mode,channels,run,cpu_ms,p95_ms,max_ms,setup_heap_bytes,allocated_bytes,pss_kib,hwm_kib,checksum'
for channels in 1 2; do
  for mode in copy scan-a scan-b scan-c fixed-ab fixed-c live-a live-b live-c; do
    adb shell "CLASSPATH=$remote/engine.jar app_process /system/bin Cost $mode $channels" | tr -d '\r' > "$out/rows"
    cat "$out/rows"
    [[ $(grep -c '^COST,' "$out/rows") == 3 ]] || exit 1
  done
done
