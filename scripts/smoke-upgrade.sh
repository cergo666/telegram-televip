#!/usr/bin/env bash
set -euo pipefail

if [[ "${SAME_VERSION_TEST:-}" == true ]]; then
    echo 'Same-version rebuild uses the APK startup tests.'
    exit 0
fi

work=$(mktemp -d)
proxy_pid=
cleanup() {
    if [[ -n "$proxy_pid" ]]; then
        adb shell settings delete global http_proxy >/dev/null || true
        if [[ -n "${port:-}" ]]; then adb reverse --remove "tcp:$port" || true; fi
        kill "$proxy_pid" 2>/dev/null || true
    fi
    rm -rf "$work"
}
trap cleanup EXIT

repo="${GITHUB_REPOSITORY:-cergo666/telegram-televip}"
if ! gh api "repos/$repo/releases/latest" > "$work/latest.json" 2> "$work/github.err"; then
    if grep -Fq 'HTTP 404' "$work/github.err" && [[ $(jq -er .first_release build/build-info.json) == true ]]; then
        echo 'No published APKs exist for the first release.'
        exit 0
    fi
    cat "$work/github.err" >&2
    exit 1
fi

previous=$(jq -er .tag_name "$work/latest.json")
code=$(jq -er .version_code build/build-info.json)
[[ "$previous" =~ ^build-([1-9][0-9]*)$ && "${BASH_REMATCH[1]}" -lt "$code" ]]

load_previous() {
    local package=$1 name
    name=$(jq -er --arg package "$package" '.apks[$package]' "$work/build-info.json")
    [[ "$name" =~ ^Telegram-[0-9.]+-TeleVip-[0-9.]+-build-[0-9]+-(web|clone)\.apk$ ]]
    gh release download "$previous" -R "$repo" -p "$name" -O "$work/$package.apk"
}

gh release download "$previous" -R "$repo" -p build-info.json -O "$work/build-info.json"
web=org.telegram.messenger.web
clone=org.telegram.messenger.tvp
load_previous "$web" &
web_download=$!
load_previous "$clone" &
clone_download=$!
wait "$web_download"
wait "$clone_download"

# The published APK still trusts the Android system store. Add an ephemeral CA
# to this disposable emulator only. The local server never forwards traffic.
openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj '/CN=TeleVip APK update test' \
    -keyout "$work/ca.key" -out "$work/ca.pem" 2> "$work/openssl.log"
openssl req -new -newkey rsa:2048 -nodes -subj '/CN=github.com' \
    -keyout "$work/server.key" -out "$work/server.csr" 2>> "$work/openssl.log"
printf 'subjectAltName=DNS:github.com\nextendedKeyUsage=serverAuth\n' > "$work/server.ext"
openssl x509 -req -in "$work/server.csr" -CA "$work/ca.pem" -CAkey "$work/ca.key" -CAcreateserial \
    -days 1 -extfile "$work/server.ext" -out "$work/server.pem"
cert="$(openssl x509 -in "$work/ca.pem" -subject_hash_old -noout).0"
adb root
adb wait-for-device
adb push "$work/ca.pem" "/data/local/tmp/$cert"
adb shell sh -s "$cert" <<'ANDROID'
set -eu
cert=$1
apex=/apex/com.android.conscrypt/cacerts
store=/system/etc/security/cacerts
mount -t tmpfs tmpfs "$store"
cp "$apex"/* "$store/"
cp "/data/local/tmp/$cert" "$store/$cert"
chmod 644 "$store"/*
chcon u:object_r:system_file:s0 "$store" "$store"/*
for pid in $(pidof zygote zygote64); do
    nsenter -t "$pid" -m -- mount --bind "$store" "$apex"
    nsenter -t "$pid" -m -- test -f "$apex/$cert"
done
ANDROID

python3 scripts/serve-upgrade.py "$work/server.pem" "$work/server.key" "$work/port" "$repo" &
proxy_pid=$!
for attempt in {1..30}; do
    [[ -s "$work/port" ]] && break
    kill -0 "$proxy_pid"
    sleep 1
done
port=$(cat "$work/port")
adb reverse "tcp:$port" "tcp:$port"
adb shell settings put global http_proxy "127.0.0.1:$port"
curl -fsS --noproxy '' --proxy "http://127.0.0.1:$port" --cacert "$work/ca.pem" -L \
    "https://github.com/$repo/releases/latest/download/update-manifest.json" | cmp - build/update-manifest.json

test_upgrade() {
    local package=$1 prefs="/data/user/0/$1/shared_prefs/TeleVip.xml"
    adb uninstall "$package"
    adb install "$work/$package.apk"
    adb shell dumpsys package "$package" | awk -v expected="${previous#build-}" \
        '/versionCode=/ { found = $1 == ("versionCode=" expected); exit } END { exit !found }'

    # Seed one changed setting, as a user would have on a previously used install.
    adb shell sh -s "$package" "$prefs" <<'ANDROID'
set -eu
app="/data/user/0/$1"
prefs=$2
owner=$(stat -c '%u:%g' "$app")
mkdir -p "${prefs%/*}"
printf '%s\n' '<?xml version="1.0" encoding="utf-8" standalone="yes" ?>' \
    '<map><boolean name="FixTLError" value="false" /><boolean name="SaveEditsHistory" value="true" /></map>' > "$prefs"
chown "$owner" "${prefs%/*}" "$prefs"
chmod 771 "${prefs%/*}"
chmod 660 "$prefs"
restorecon -RF "${prefs%/*}"
ANDROID
    adb shell appops set "$package" REQUEST_INSTALL_PACKAGES allow
    adb logcat -c
    adb shell am start -n "$package/org.telegram.ui.LaunchActivity"
    if ! python3 scripts/upgrade-ui.py "$package" "$code"; then
        adb logcat -d -s TeleVipBuild AndroidRuntime:E
        return 1
    fi
    adb logcat -d -s TeleVipBuild | grep -F "Found build-$code"
    adb logcat -c
    adb shell am start -n "$package/org.telegram.ui.LaunchActivity"
    for attempt in {1..30}; do
        logs=$(adb logcat -d -s TeleVipBuild AndroidRuntime:E)
        if [[ "$logs" == *'Telegram updater hook installed'* ]]; then
            [[ "$logs" != *'First-install settings applied'* ]]
            adb shell cat "$prefs" | grep -F 'name="FixTLError" value="false"'
            if [[ $(jq -er .module_tag build/build-info.json) =~ ^v?2\. ]]; then
                adb shell cat "$prefs" | grep -F 'name="EditHistory" value="true"'
            fi
            return
        fi
        sleep 2
    done
    printf '%s\n' "$logs" >&2
    return 1
}
test_upgrade "$web"
test_upgrade "$clone"
