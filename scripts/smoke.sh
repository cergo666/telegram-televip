#!/usr/bin/env bash
set -euo pipefail

launch() {
    local package=$1 logs
    adb logcat -c
    adb shell am start -W -n "$package/org.telegram.ui.LaunchActivity"

    for attempt in {1..30}; do
        logs=$(adb logcat -d -s TeleVipBuild:I AndroidRuntime:E)
        if [[ "$logs" == *'Telegram updater hook installed'* &&
              "$logs" == *'Checking GitHub Releases for build'* ]] &&
            adb shell pidof "$package" >/dev/null; then
            printf '%s\n' "$logs"
            adb shell am force-stop "$package"
            return 0
        fi
        sleep 2
    done

    adb logcat -d -t 1500 | tail -250
    return 1
}

web=org.telegram.messenger.web
parallel=org.telegram.messenger.tvp
parallel_apk=$(jq -er --arg package "$parallel" '.apks[$package]' build/build-info.json)
adb install build/Telegram.apk
adb install "build/$parallel_apk"
adb shell pm path "$web"
adb shell pm path "$parallel"
launch "$parallel"
adb install -r "build/$parallel_apk"
adb uninstall "$web"
web_apk=$(jq -er --arg package "$web" '.apks[$package]' build/build-info.json)
adb install "build/$web_apk"
launch "$web"

# A fresh process in the same interval should keep the last-check timestamp.
adb logcat -c
adb shell am start -W -n "$web/org.telegram.ui.LaunchActivity"
sleep 4
logs=$(adb logcat -d -s TeleVipBuild:I AndroidRuntime:E)
[[ "$logs" == *'Telegram updater hook installed'* ]]
[[ "$logs" != *'Checking GitHub Releases for build'* ]]
adb shell pidof "$web" >/dev/null
printf 'Verified that restarting Telegram did not repeat the update check.\n'
