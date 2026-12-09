#!/usr/bin/env bash
set -euo pipefail

tools="$ANDROID_HOME/build-tools/36.0.0"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
umask 077
printf '%s' "${APK_KEYSTORE_BASE64:?}" | base64 --decode > "$work/release.p12"
unset APK_KEYSTORE_BASE64

jar_url=https://github.com/JingMatrix/LSPatch/releases/download/v1.2/lspatch-v1.2-487-release.jar
curl -fsSL --retry 3 "$jar_url" -o "$work/lspatch.jar"
printf '%s  %s\n' d238fdc414d121b7fa454d8b4ccf420df3a8c97d563761861ff92bd9c5da2165 "$work/lspatch.jar" | sha256sum --check
version_code=$(jq -er .version_code build/build-info.json)
web_package=org.telegram.messenger.web
parallel_package=org.telegram.messenger.tvp
web_apk=$(jq -er --arg package "$web_package" '.apks[$package]' build/build-info.json)
parallel_apk=$(jq -er --arg package "$parallel_package" '.apks[$package]' build/build-info.json)
[[ "$web_apk" =~ ^Telegram-[0-9.]+-TeleVip-[0-9.]+(-build-$version_code)?-web\.apk$ ]]
[[ "$parallel_apk" =~ ^Telegram-[0-9.]+-TeleVip-[0-9.]+(-build-$version_code)?-clone\.apk$ ]]

patch() {
    local input=$1 filename=$2 package=$3
    shift 3
    if ! java -jar "$work/lspatch.jar" --version-code "$version_code" \
        -k "$work/release.p12" "$APK_KEYSTORE_PASSWORD" telegram-televip "$APK_KEYSTORE_PASSWORD" \
        -m build/TeleVip.apk -o "$work" "$@" "$input" > "$work/lspatch.log" 2>&1; then
        cat "$work/lspatch.log"
        return 1
    fi

    local output="build/$filename" certs fingerprint badging
    mv "$work/$(basename "$input" .apk)-487-lspatched.apk" "$output"
    "$tools/zipalign" -c -P 4 4 "$output"
    certs=$("$tools/apksigner" verify --print-certs "$output")
    fingerprint=$(sed -n 's/^Signer #1 certificate SHA-256 digest: //p' <<< "$certs")
    test "$fingerprint" = "$(cat scripts/signing-cert.sha256)"
    badging=$("$tools/aapt" dump badging "$output")
    [[ "$badging" == "package: name='$package' versionCode='$version_code'"* ]]
    local label=Telegram
    if [[ "$package" == "$parallel_package" ]]; then label=TeleVip; fi
    grep -Fxq "application-label:'$label'" <<< "$badging"
    printf 'Verified launcher label %s for %s\n' "$label" "$package"
    python3 scripts/verify-embedded.py "$output" "$input"
}

patch build/Telegram.apk "$web_apk" "$web_package" --name 'Telegram'
python3 scripts/clone.py build/Telegram.apk "$work/parallel-unsigned.apk"
"$tools/zipalign" -f -P 16 4 "$work/parallel-unsigned.apk" "$work/Parallel.apk"
patch "$work/Parallel.apk" "$parallel_apk" "$parallel_package" --name 'TeleVip'
unset APK_KEYSTORE_PASSWORD

(cd build && sha256sum "$web_apk" "$parallel_apk" > SHA256SUMS)
