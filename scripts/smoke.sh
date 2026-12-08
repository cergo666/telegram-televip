#!/usr/bin/env bash
set -euo pipefail

start_launcher() {
    local package=$1 component result
    component=$(adb shell cmd package resolve-activity --brief \
        -a android.intent.action.MAIN -c android.intent.category.LAUNCHER -p "$package" | tail -n 1)
    [[ "$component" == "$package/"* ]]
    result=$(adb shell am start -W -a android.intent.action.MAIN \
        -c android.intent.category.LAUNCHER -n "$component")
    printf '%s\n' "$result"
    grep -Fxq 'Status: ok' <<< "$result"
}

main_process_is_healthy() {
    local package=$1 crash
    crash=$(adb logcat -b crash -d -s AndroidRuntime:E)
    [[ "$crash" != *"Process: $package, PID:"* ]] && adb shell pidof "$package" >/dev/null
}

launch() {
    local package=$1 logs
    adb logcat -b all -c
    start_launcher "$package"

    for attempt in {1..30}; do
        logs=$(adb logcat -d -s TeleVipBuild:I AndroidRuntime:E)
        if [[ "$logs" == *'Telegram updater hook installed'* &&
              "$logs" == *'Checking GitHub Releases for build'* ]] &&
            adb shell pidof "$package" >/dev/null; then
            sleep 2
            main_process_is_healthy "$package"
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
adb logcat -b all -c
start_launcher "$web"
sleep 4
logs=$(adb logcat -d -s TeleVipBuild:I AndroidRuntime:E)
[[ "$logs" == *'Telegram updater hook installed'* ]]
[[ "$logs" != *'Checking GitHub Releases for build'* ]]
main_process_is_healthy "$web"
printf 'Verified that restarting Telegram did not repeat the update check.\n'
