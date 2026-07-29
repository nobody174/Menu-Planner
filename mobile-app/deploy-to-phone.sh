#!/bin/bash
# Build the debug APK and install it on the phone over the existing wireless
# ADB connection. If the connection has dropped (phone rebooted, wireless
# debugging toggled off/on, changed networks), reconnect with:
#   adb connect <ip>:<port>
# using the IP:port shown on the phone's Settings > Developer options >
# Wireless debugging screen (NOT the one-time pairing screen - that's only
# needed once per device, this is the day-to-day port).
set -e

ADB="$LOCALAPPDATA/Android/Sdk/platform-tools/adb.exe"
APK="android/app/build/outputs/apk/debug/app-debug.apk"

cd "$(dirname "$0")"

echo "Checking device connection..."
DEVICE=$("$ADB" devices | grep "device$" | head -1 | cut -f1)
if [ -z "$DEVICE" ]; then
    echo "No device connected. Reconnect with: adb connect <phone-ip>:<port>"
    echo "(Find the port on the phone: Settings > Developer options > Wireless debugging)"
    exit 1
fi
echo "Using device: $DEVICE"

echo "Building debug APK..."
(cd android && ./gradlew assembleDebug)

echo "Installing on phone..."
"$ADB" -s "$DEVICE" install -r "$APK"

echo "Done. Launch \"Menu Planner\" on the phone."
