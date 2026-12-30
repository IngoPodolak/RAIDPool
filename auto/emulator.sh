#!/bin/bash
# Karte im Emulator zeichnen lassen und die Bilder einsammeln
chmod +x gradlew; ./gradlew --no-daemon -q :app:dependencyInsight --dependency org.maplibre.gl:android-sdk --configuration githubDebugRuntimeClasspath | grep -m3 "maplibre.gl:android-sdk"; ./gradlew --no-daemon assembleGithubDebug assembleGithubDebugAndroidTest || exit 1
adb install -r app/build/outputs/apk/github/debug/app-github-debug.apk && adb install -r app/build/outputs/apk/androidTest/github/debug/app-github-debug-androidTest.apk || exit 1
adb logcat -c
adb shell am instrument -w app.rondo.drive.test/androidx.test.runner.AndroidJUnitRunner | tee result.txt
mkdir -p shots; adb pull /sdcard/Android/data/app.rondo.drive/files/shots/. shots/; adb logcat -d | grep -E "Route |AndroidRuntime|FATAL|Mbgl|MapLibre" | tail -150 > shots/log.txt; cp result.txt shots/; adb logcat -d -b crash,main | grep -E ' (F|E) (DEBUG|libc|AndroidRuntime|TestRunner)|Abort message|TestRunner' | tail -90 > shots/absturz.txt
grep -q "^OK" result.txt
