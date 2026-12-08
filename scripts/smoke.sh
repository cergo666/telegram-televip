#!/usr/bin/env bash
set -euo pipefail

package=org.telegram.messenger.web
adb install build/telegram-televip.apk
adb logcat -c
adb shell am start -W -n "$package/org.telegram.ui.LaunchActivity"

hook_ready='Telegram updater hook installed'
release_check='Checking GitHub Releases for build'
for attempt in {1..30}; do
    logs=$(adb logcat -d -s TeleVipBuild:I AndroidRuntime:E)
    if [[ "$logs" == *"$hook_ready"* && "$logs" == *"$release_check"* ]] &&
        adb shell pidof "$package" >/dev/null; then
        printf '%s\n' "$logs"
        exit 0
    fi
    sleep 2
done

adb logcat -d -t 1500 | tail -250
exit 1
