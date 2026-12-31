#!/usr/bin/env bash
set -euo pipefail

start_launcher() {
    local package=$1 component result
    component=$(adb shell cmd package resolve-activity --brief \
        -a android.intent.action.MAIN -c android.intent.category.LAUNCHER -p "$package" | tail -n 1)
    [[ "$component" == "$package/"* ]]
    result=$(adb shell am start -a android.intent.action.MAIN \
        -c android.intent.category.LAUNCHER -n "$component")
    printf '%s\n' "$result"
    [[ "$result" != *'Error:'* ]]
}

main_process_is_healthy() {
    local package=$1 crash
    crash=$(adb logcat -b crash -d -s AndroidRuntime:E)
    [[ "$crash" != *"Process: $package, PID:"* ]] && adb shell pidof "$package" >/dev/null
}

wait_for_startup() {
    local package=$1 require_check=$2 logs foreground
    for attempt in {1..30}; do
        logs=$(adb logcat -d -s TeleVipBuild:I AndroidRuntime:E)
        foreground=$(adb shell dumpsys activity activities | grep -E 'topResumedActivity=|mResumedActivity:' || true)
        if [[ "$logs" == *'Telegram updater hook installed'* &&
            "$logs" == *'Registered Telegram API identity configured'* &&
            "$logs" == *'Telegram sign-in hook installed'* && "$foreground" == *"$package/"* ]] &&
            [[ "$require_check" == false || "$logs" == *'Checking GitHub Releases for build'* ]]; then
            sleep 2
            main_process_is_healthy "$package"
            printf '%s\n' "$logs"
            return 0
        fi
        sleep 2
    done

    printf 'Startup checks did not pass for %s\n' "$package" >&2
    adb logcat -d -s TeleVipBuild:V AndroidRuntime:E >&2
    adb logcat -b crash -d >&2
    adb shell dumpsys activity activities | sed -n '/topResumedActivity=\|mResumedActivity:/p' >&2
    return 1
}

launch() {
    local package=$1
    adb logcat -b all -c
    start_launcher "$package"
    wait_for_startup "$package" true
    local logs
    logs=$(adb logcat -d -s TeleVipBuild:I)
    [[ "$logs" == *'First-install settings applied'* ]]
    [[ "$logs" != *'Bundled preset includes unsupported settings'* ]]
    adb shell am force-stop "$package"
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
wait_for_startup "$web" false
logs=$(adb logcat -d -s TeleVipBuild:I AndroidRuntime:E)
[[ "$logs" == *'Telegram updater hook installed'* ]]
[[ "$logs" != *'Checking GitHub Releases for build'* ]]
[[ "$logs" != *'First-install settings applied'* ]]
main_process_is_healthy "$web"
printf 'Verified that restarting Telegram did not repeat the update check.\n'
