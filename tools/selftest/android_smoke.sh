#!/bin/bash
# Installs the freshly built APK on an Android emulator, launches it, checks it stays up, that sign-in links
# reach the app, and that the web layer threw no errors. Screenshots and logs are uploaded with the run.
set -x
adb install -r -g ComeOff.apk || exit 1
adb logcat -c
adb logcat -G 16M || true
( adb logcat -v time > logcat.txt 2>&1 & echo $! > logcat.pid )
adb shell am start -W -n in.comeoff.app/.MainActivity
sleep 35
adb exec-out screencap -p > android-start.png
adb shell am start -W -a android.intent.action.VIEW -d "in.comeoff.app://auth?selftest=1" in.comeoff.app
sleep 6
adb exec-out screencap -p > android-deeplink.png
adb shell input keyevent KEYCODE_HOME
sleep 20
kill $(cat logcat.pid) 2>/dev/null; sleep 1
grep -E "Capacitor/Console|AppPlugin|AndroidRuntime|ActivityManager.*comeoff|lowmemorykiller|Process in.comeoff|FATAL|crash" logcat.txt | tail -100
adb shell pidof in.comeoff.app || { echo "APP NOT RUNNING"; grep -iE "in\.comeoff|chromium|webview|renderer|Killing|died|lowmem|OOM" logcat.txt | grep -v ColorBuffer | tail -60; exit 1; }
if grep -E "AndroidRuntime: FATAL|Capacitor/Console.*(Uncaught|TypeError|ReferenceError|SyntaxError)" logcat.txt; then echo "ERRORS FOUND"; exit 1; fi
grep -E "COMEOFF-SELFTEST" logcat.txt
grep -q "COMEOFF-SELFTEST boot ok" logcat.txt || { echo "APP DID NOT FINISH STARTING"; exit 1; }
grep -q "COMEOFF-SELFTEST deeplink in.comeoff.app://auth" logcat.txt || { echo "SIGN-IN LINK DID NOT REACH THE APP"; exit 1; }
echo "ANDROID SMOKE OK"
