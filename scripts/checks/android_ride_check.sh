#!/bin/bash
set -x
adb wait-for-device
adb shell settings put global window_animation_scale 0
adb shell settings put global transition_animation_scale 0
adb shell settings put global animator_duration_scale 0
adb shell getprop ro.build.version.release
if echo "$*" | grep -q DIAG; then python3 scripts/checks/android_diag.py || true; else python3 scripts/checks/android_ride_check.py || true; fi
exit 0
