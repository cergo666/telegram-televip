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
if ! java -jar "$work/lspatch.jar" --version-code "$version_code" \
    -k "$work/release.p12" "$APK_KEYSTORE_PASSWORD" telegram-televip "$APK_KEYSTORE_PASSWORD" \
    -m build/TeleVip.apk -o "$work" build/Telegram.apk > "$work/lspatch.log" 2>&1; then
    cat "$work/lspatch.log"
    exit 1
fi
unset APK_KEYSTORE_PASSWORD
mv "$work/Telegram-487-lspatched.apk" build/telegram-televip.apk

"$tools/zipalign" -c -P 4 4 build/telegram-televip.apk
certs=$("$tools/apksigner" verify --print-certs build/telegram-televip.apk)
fingerprint=$(sed -n 's/^Signer #1 certificate SHA-256 digest: //p' <<< "$certs")
test "$fingerprint" = "$(cat scripts/signing-cert.sha256)"
badging=$("$tools/aapt" dump badging build/telegram-televip.apk)
[[ "$badging" == "package: name='org.telegram.messenger.web' versionCode='$version_code'"* ]]
python3 scripts/verify-embedded.py
(cd build && sha256sum telegram-televip.apk > telegram-televip.apk.sha256)
